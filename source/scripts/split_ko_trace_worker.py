"""Instrument the archived DH6 native branch without changing the policies."""
from collections import defaultdict
import gzip
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts import damage_counter_terminal as original
from scripts.damage_counter_expansion import ledger
from scripts.damage_counter_mechanics import components
from scripts.hs4_register import ref,verify
from scripts.panel_response_worker import source_context

# Only event fields useful for the public timeline are retained. In particular,
# a draw conveys its occurrence and seat, never its card ID.
LOG_TYPES={0:'shuffle',2:'turn_start',3:'turn_end',4:'draw',5:'draw',
           6:'move_card',7:'move_face_down',8:'switch',9:'change',10:'play',
           11:'attach',12:'evolve',13:'devolve',14:'move_attached',15:'attack',
           16:'hp_change',17:'poison',18:'burn',19:'sleep',20:'paralyze',
           21:'confuse',22:'coin',23:'result'}
LOG_NAMES={v.replace('_',''):k for k,v in LOG_TYPES.items() if k not in (5,7)}
LOG_NAMES.update(drawreverse=5,movecardreverse=7,hpchange=16,specialcondition=21)
LOG_FIELDS=('playerIndex','fromArea','toArea','serialActive','serialBench',
            'cardIdActive','cardIdBench','serialBefore','serialAfter','cardIdBefore','cardIdAfter',
            'attackId','cardIdTarget','serialTarget','value','putDamageCounter','head','result','reason')


def log_entries(entries):
    events=[]
    for event in entries or ():
        k=event['type']
        t=LOG_NAMES.get(k.lower().replace('_','')) if isinstance(k,str) else k
        if t not in LOG_TYPES:
            continue
        obj={'event':LOG_TYPES[t],**{f:event[f] for f in LOG_FIELDS if f in event}}
        visible_move=t==6 and (event.get('fromArea') in (3,4,5,7) or event.get('toArea') in (3,4,5,7))
        if visible_move or t in (10,11,12,13,14,15,16,17,18,19,20,21):
            for k in ('cardId','serial'):
                if k in event:
                    obj[k]=event[k]
        events.append(obj)
    return events


def pokemon(card):
    if not card:
        return None
    return {'id':card['id'],'serial':card['serial'],'hp':card['hp'],
            'energy':card.get('energies',[]),'appeared_this_turn':card.get('appearThisTurn'),
            'tools':[o['id'] for o in card.get('tools',[]) if o]}


def board(current):
    return [{'prizes':len(p['prize']),'hand_count':p['handCount'],'deck_count':p['deckCount'],
             'active':[pokemon(c) for c in p['active'] if c],
             'bench':[pokemon(c) for c in p['bench'] if c],
             'status':[k for k in ('poisoned','burned','asleep','paralyzed','confused') if p.get(k)]}
            for p in current['players']]


def observed(view):
    cur=view['current']
    m=view.get('select')
    context=m.get('context') if m else None
    if context=='DamageCounterAny':
        context=14
    return {'round':cur.get('round'),'turn':cur['turn'],'seat':cur['yourIndex'],'result':cur['result'],
            'board':board(cur),'context':context,
            'legal_attacks':[o['attackId'] for o in m['option'] if o['type'] in (13,'Attack')] if m else [],
            'counters':m.get('remainDamageCounter') if m else None,
            'effect_source':(m.get('effect') or {}).get('serial') if m else None,
            'prize_selection':bool(m and context in (7,'ToHand') and m['option']
                                   and all(q.get('area')==6 and q.get('playerIndex')==cur['yourIndex'] for q in m['option']))}


def chosen(view,positions):
    m=view.get('select')
    cur=view['current']
    if not m:
        return []
    actions=[]
    for i in positions:
        opt=m['option'][i]
        item={f:opt[f] for f in ('type','area','index','playerIndex','inPlayArea','inPlayIndex','attackId')
              if f in opt}
        area=opt.get('area')
        if area in (4,5) and 'index' in opt:
            side=opt.get('playerIndex',cur['yourIndex'])
            slots=cur['players'][side]['active' if area==4 else 'bench']
            pos=opt['index']
            if 0<=pos<len(slots) and slots[pos]:
                item['target']=pokemon(slots[pos])
        actions.append(item)
    return actions


class ObservedEngine:
    def __init__(self,engine):
        self.engine=engine
        self.events=[]
        self.before=None

    def __getattr__(self,name):
        return getattr(self.engine,name)

    def step(self,state,action):
        o=state['observation']
        if self.before is None:
            self.before=observed(o)
        after=self.engine.step(state,action)
        view=after['observation']
        self.events.append({'selection_indices':list(action),'selected':chosen(o,action),
                            'logs':log_entries(view.get('logs')),'after':observed(view)})
        return after


def save_gzip(path,data):
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt',encoding='utf-8',compresslevel=4) as stream:
        json.dump(data,stream,ensure_ascii=False,separators=(',',':'))
    os.replace(tmp,path)
    return ref(path)


def factual_trace(case):
    with gzip.open(verify(case['source']),'rt',encoding='utf-8') as stream:
        replay=json.load(stream)
    aligned,_,_,frames,_=source_context(replay,case['source']['sha256'])
    start=next((n for n,(r,t) in enumerate(aligned) if (r['seat'],r['step'])==(case['task']['seat'],case['step'])),None)
    if start is None:
        raise ValueError('Factual source root is unaligned')
    first,target=aligned[start]
    terminal=target['terminal_visual_index']
    result=frames[terminal]['current']['result']
    items=[]
    for r,t in aligned[start:]:
        if t['terminal_visual_index']!=terminal:
            break
        frame=frames[t['visual_index']+1]
        view=r['observation']
        items.append({'source_step':r['step'],'before':observed(view),
                      'selected':chosen(view,frame['selected']),
                      'logs':log_entries(frame.get('logs'))})
    end=frames[terminal]['current']
    return {'factual_physical_winner':result,'steps':items,
            'final_turn':end['turn'],'final_board':board(end),'original_actual_episode':True}


def replay(entry,config,runtime,engine,prior,binding,output,check):
    case=entry['case']
    old={(r['hand'],r['batch']):r for r in ledger(entry['world_bank'])}
    results=[]
    traced=defaultdict(list)
    original_branch=original.branch
    def trace(engine,root,origin,first,actor,opp,rule,seed,check,full,transcript):
        wrapper=ObservedEngine(engine)
        try:
            return original_branch(wrapper,root,origin,first,actor,opp,rule,seed,check,full,transcript)
        finally:
            traced[seed].append({'root':wrapper.before,'events':wrapper.events})

    raw=factual_trace(case)
    original_ref=save_gzip(output/'ACTUAL_EPISODE_PATH.json.gz',raw)

    def checkpoint(bank):
        key=(bank['hand'],bank['batch'])
        expected=old[key]['paired_worlds']
        found=bank['paired_worlds']
        if [r['seed'] for r in found]!=[r['seed'] for r in expected]:
            raise ValueError('Original independent world seed order differs')
        records=[]
        for archived,current in zip(expected,found,strict=True):
            seed=current['seed']
            records.append({'seed':seed,'archived':archived['arms'],'replayed':current['arms'],
                            'exact_summary_match':archived==current,'traces':traced.pop(seed,[])})
        if traced:
            raise ValueError('A trace was not attributed to the registered bank')
        artifact=save_gzip(output/f'{key[0]}_{key[1]}.json.gz',{'case':case,'hand':key[0],'batch':key[1],'pairs':records})
        rec={'file':artifact,'hand':key[0],'batch':key[1],'rows':len(records),
             'summary_exact':sum(v['exact_summary_match'] for v in records),
             'both_chains':sum(len(v['traces'])==2 and all(t['root'] is not None for t in v['traces']) for v in records)}
        append_series(output/'BANKS.jsonl',rec)
        results.append(rec)

    with patch.object(original,'branch',trace):
        rebuilt=original.calculate(case,runtime,engine,prior,binding,config,check,checkpoint)
    if len(results)!=4:
        raise ValueError('A source did not reconstruct both banks in both bound hand conditions')
    proof=output/'TRACE_RESULT.json'
    atomic_json(proof,{'at':utcnow(),'case':case,'score_reference':entry['world_bank'],'actual':original_ref,
        'old_metrics':entry['old_metrics'],'rebuilt_metrics':rebuilt['metrics'],'trace_banks':results,
        'exact_original_summary':sum(x['summary_exact'] for x in results),
        'full_pairs':sum(x['both_chains'] for x in results)})
    return ref(proof)


def worker(path):
    params=read_json(path)
    plan=read_json(verify(params['protocol']))
    for p in plan['runtime']:
        verify(p)
    roster=read_json(verify(plan['roster']))
    original_config=read_json(verify(roster['original_binding']))
    calibration=read_json(verify(roster['calibration_protocol']))
    runtime,engine,prior=components(calibration)
    binding=read_json(verify(calibration['official_formal_binding']))
    def check():
        if time.time()>=params['deadline']-25:
            raise TimeoutError('The replay worker reached the original owned wall time')
    proofs=[]
    for slot in params['slots']:
        entry=next(r for r in roster['cases'] if r['case']['slot']==slot)
        out=path.parent/f'case-{slot:02d}'
        out.mkdir()
        proofs.append(replay(entry,original_config,runtime,engine,prior,binding,out,check))
    atomic_json(path.parent/'RESULT.json',{'proofs':proofs})


def smoke():
    from scripts.split_ko_trace_binding import STUDY

    plan=read_json(STUDY/'ORIGINAL_WORLD_ROSTER.json')
    entry=next(item for item in plan['cases'] if item['case']['slot']==18)
    source=read_json(verify(plan['calibration_protocol']))
    binding=read_json(verify(source['official_formal_binding']))
    runtime,engine,prior=components(source)
    expected={(r['hand'],r['batch']):r['paired_worlds'][0] for r in ledger(entry['world_bank'])}
    captured=defaultdict(list)
    frozen=original.branch
    bound=time.monotonic()+300
    def check():
        if time.monotonic()>=bound:
            raise TimeoutError('Native rehearsal reached its deadline')
    def instrument(engine,root,origin,first,actor,opp,rule,seed,check,full,transcript):
        observer=ObservedEngine(engine)
        answer=frozen(observer,root,origin,first,actor,opp,rule,seed,check,full,transcript)
        if len(observer.events)!=answer['steps'] or observer.before is None:
            raise ValueError('Native replay observer dropped a step')
        captured[seed].append({'actions':len(observer.events),'public_start':observer.before})
        return answer
    banks=[]
    with patch.object(original,'branch',instrument):
        original.calculate(entry['case'],runtime,engine,prior,binding,{'batches_per_hand':1,'worlds_per_batch':1,'gap':.025},check,banks.append)
    if len(banks)!=2 or any(b['paired_worlds']!=[expected[b['hand'],b['batch']]] for b in banks):
        raise ValueError('Single anchored pair did not exactly reconstruct')
    factual=factual_trace(entry['case'])
    if not factual['steps']:
        raise ValueError('Factual trace is missing')
    result=STUDY/'TRACE_TECHNICAL_FIXTURE.json'
    if result.exists():
        raise FileExistsError(result)
    atomic_json(result,{'at':utcnow(),'case':entry['case']['task']['id'],'reproduced_original_outcomes':True,
        'banks':banks,'observation_coverage':dict(captured),'actual_trace_actions':len(factual['steps']),
        'runtime':ref(Path(__file__).resolve()),'new_games':0})
    print(ref(result),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='--smoke':
        smoke()
    else:
        worker(Path(sys.argv[1]).resolve())
