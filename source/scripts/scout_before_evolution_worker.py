"""Use the native engine to verify Recon Directive before its source evolves."""
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone, rank
from scripts.hs4_register import ref,verify
from scripts.main_sequence_discovery import available,pokemon,scan
from scripts.panel_response_worker import live_source,native_root,source_context

FAMILY='draw_before_evolving_source'


def find_evolution(view,serial,card_serial):
    menu=view.get('select')
    if not menu or menu['context']!=0:
        return None
    own=view['current']['players'][view['current']['yourIndex']]
    hand=own['hand']
    for i,entry in enumerate(menu['option']):
        if entry['type']!=9 or hand[entry['index']]['serial']!=card_serial:
            continue
        target=pokemon(own,entry['inPlayArea'],entry['inPlayIndex'])
        if target and target['serial']==serial:
            return [i]
    return None


def forced_order(actor,engine,start,origin,old,first,seed,check):
    """Complete at most one planned evolution, retaining the baseline actor in the draw prompt."""
    engine.reset_branch_rng(seed)
    view=decision_view(start['observation'],origin)
    cur=view['current']; seat=cur['yourIndex']; turn=cur['turn']; rd=cur['round']
    index=view['select']['option'][old[0]]
    player=cur['players'][seat]
    evolution_card=player['hand'][index['index']]
    card,card_serial=evolution_card['id'],evolution_card['serial']
    serial=pokemon(player,index['inPlayArea'],index['inPlayIndex'])['serial']
    state=start
    action=first
    evolution=False
    path=[]
    for _ in range(12):
        check()
        option=view['select']['option'][action[0]] if len(action)==1 else {}
        evolution=option.get('type')==9 and find_evolution(view,serial,card_serial)==action
        validate_action(view,action)
        path.append({'context':view['select']['context'],'action':action,'option_type':option.get('type')})
        state=engine.step(state,action)
        view=decision_view(state['observation'],origin)
        cur,menu=view['current'],view['select']
        if evolution:
            owned=cur['players'][seat]
            board=[*owned['active'],*owned['bench']]
            done=any(p and p['id']==card and p['serial']==card_serial
                     and any(prior['serial']==serial for prior in p.get('preEvolution',())) for p in board)
            return {'completed_evolution':done,'hand_count':owned['handCount'],'deck_count':owned['deckCount'],
                    'path':path,'terminal':cur['result']}
        if not menu or (cur['round'],cur['turn'],cur['yourIndex'])!=(rd,turn,seat):
            break
        if menu['context']==0:
            planned=find_evolution(view,serial,card_serial)
            if planned is None:
                break
            actor.choose(view)
            action=planned
            continue
        if menu['context']!=7:
            break
        action=actor.choose(view)
    return {'completed_evolution':False,'path':path,'reason':'original evolution no longer executable in the bounded effect'}


def compare(item,runtime,engine,prior,n,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent

    source=item['source']
    task=item['task'];seat=task['seat'];step=item['root']['step']
    with gzip.open(verify(source),'rt',encoding='utf-8') as f:
        game=json.load(f)
    aligned,_,raw,frames,_=source_context(game,source['sha256'])
    actor=DirectHandAgent(runtime,seat,task)
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        check()
        view=row['observation']
        old=actor.choose(view)
        if old!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen DH1-off prefix differs from the recorded action')
        if row['step']==step:
            break
    else:
        raise ValueError('The fixed evolution root does not exist')
    pick,_=available(view,old)
    if not pick or pick[0]!=FAMILY or old!=item['root']['baseline'] or [pick[1]['index']]!=item['root']['proposed']:
        raise ValueError('Public rule or recorded DH1-off action differs from the fixed fixture')
    token=raw[step][seat]['observation'].get('search_begin_input')
    proposal=prior.proposal(actor.tracker._pf1_belief,view,actor.deck)
    if not token or proposal is None:
        return {'classification':'unavailable','reason':'native root or public prior unavailable'}
    worlds,seeds=proposal.bank(f"{source['sha256']}:{step}:DH7-recon-evolve-proof",'independent-mechanics',n)
    rows=[]
    for w,seed in zip(worlds,seeds,strict=True):
        try:
            root=native_root(engine,view,token.encode('ascii'),w,seed)
            plain=forced_order(clone(actor),engine,root,view,old,old,seed,check)
            scout=forced_order(clone(actor),engine,root,view,old,item['root']['proposed'],seed,check)
            rows.append({'seed':seed,'base':plain,'scout_first':scout})
        except ValueError as exc:
            rows.append({'seed':seed,'unavailable':str(exc)})
        finally:
            engine.end()
    complete=[r for r in rows if 'base' in r and r['base']['completed_evolution'] and r['scout_first']['completed_evolution']]
    if len(complete)!=n:
        label='incomplete_or_original_evolution_unavailable'
    elif all(r['scout_first']['hand_count']==r['base']['hand_count']+1 for r in complete):
        label='additional_card_and_same_evolution'
    else:
        label='no_consistent_additional_card'
    return {'classification':label,'pairs':rows}


def worker(file):
    from ptcg_lab.evaluate import load_official

    params=read_json(file)
    plan=read_json(verify(params['protocol']))
    for r in plan['runtime']:
        verify(r)
    cfg=read_json(verify(plan['calibration_protocol']))
    official=read_json(verify(cfg['official_formal_binding']))
    for component in read_json(verify(cfg['native_windows_official']))['files'].values():
        verify(component)
    runtime,engine,prior=components(cfg)
    out=file.parent
    make=load_official(out)
    seen=set(params['excluded'])
    def check():
        if time.time()>=params['deadline']-25:
            raise TimeoutError('Mechanical worker exceeded its hard deadline')
    journal=out/'MECHANICS.jsonl'
    for i,task in enumerate(params['tasks'],1):
        check()
        tick=time.monotonic()
        row=live_source(out,task,official,runtime,make)
        trace=row['source_trace_sha256']
        if trace in seen:
            raise ValueError('A fresh full BO3 source repeats known data')
        seen.add(trace)
        roots=[r for r in scan(row)['roots'] if r['family']==FAMILY]
        focus=min(roots,key=lambda r:rank(str(task['policy_seed']),'DH7-recon-evolution-mechanics',r['step']),default=None)
        check_result=compare({**row,'root':focus},runtime,engine,prior,plan['worlds_per_checked_root'],check) if focus else None
        append_series(journal,{**row,'qualifying_roots':len(roots),'frozen_root':focus,'native_mechanics':check_result,
                               'elapsed_seconds':time.monotonic()-tick})
        atomic_json(out/'PROGRESS.json',{'at':utcnow(),'complete':i,'target':len(params['tasks'])})
    atomic_json(out/'RESULT.json',{'journal':ref(journal),'count':len(params['tasks'])})


def smoke():
    from scripts.hs4_register import AUTONOMY
    from scripts.main_action_discovery import STUDY

    discover=read_json(STUDY/'SECONDARY_SEQUENCE_DISCOVERY.json')
    state=read_json(AUTONOMY/'state.json')
    protocol=read_json(verify(state['forward_phases']['DH7']['protocol']))
    cfg=read_json(verify(protocol['calibration_protocol']))
    runtime,engine,prior=components(cfg)
    pool=[row for row in discover['rows'] if any(root['family']==FAMILY and root['native_token'] for root in row['roots'])]
    cases=[]
    deadline=time.monotonic()+600
    def check():
        if time.monotonic()>deadline:
            raise TimeoutError('Historical Recon Directive fixture reached its hard deadline')
    for seat in (0,1):
        row=next(r for r in pool if r['task']['seat']==seat)
        root=next(z for z in row['roots'] if z['family']==FAMILY and z['native_token'])
        proof=compare({**row,'root':root},runtime,engine,prior,2,check)
        cases.append({'task':row['task'],'source':row['source'],'root':root,'proof':proof})
    output=STUDY/'SCOUT_EVOLVE_HISTORICAL_FIXTURES.json'
    if output.exists():
        raise FileExistsError(output)
    atomic_json(output,{'at':utcnow(),'historical_only':True,'new_strength_credit':0,'cases':cases})
    print(ref(output),[r['proof']['classification'] for r in cases],flush=True)


if __name__=='__main__':
    if sys.argv[1]=='--smoke':
        smoke()
    else:
        worker(Path(sys.argv[1]).resolve())
