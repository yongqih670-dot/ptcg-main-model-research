"""Generate disjoint baseline series and independently score a fixed public intervention."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.pad_mind_bend import alternative
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import native_grid
from scripts.main_action_discovery import audit_series, STUDY
from scripts.panel_response_worker import live_source, material_check, source_context
from scripts.target_selection_precision import effect_label, paired_stats


def evaluate(subject,runtime,binding,engine,prior,plan,check,checkpoint):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.opponent_hand_search import Rollout

    path = verify(subject['source'])
    digest = subject['source']['sha256']
    task = subject['task']
    want = subject['root']
    seat = task['seat']
    with gzip.open(path,'rt',encoding='utf-8') as fh:
        replay = json.load(fh)
    aligned,_,steps,frames,history = source_context(replay,digest)
    actor = DirectHandAgent(runtime,seat,task)
    for observed,target in aligned:
        if observed['seat']!=seat:
            continue
        check()
        origin = observed['observation']
        baseline = actor.choose(origin)
        if baseline!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen DH1-off no longer reproduces the factual prefix')
        if observed['step']==want['step']:
            break
    else:
        raise ValueError('A scheduled public root is absent')
    candidate=alternative(origin,baseline)
    if (baseline,candidate)!=(want['base'],want['alternative']):
        raise ValueError('The original action or fixed public proposal changed')
    validate_action(origin,baseline)
    validate_action(origin,candidate)
    token=steps[want['step']][seat]['observation'].get('search_begin_input')
    proposal=prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
    factual=target['opponent_hand']
    if not token or proposal is None or proposal.condition(factual) is None:
        return {'case':subject,'unavailable':'missing native token or factual hand support'}
    prefix=[(o,act) for k,who,o,act in history if k<want['step'] and who==1-seat]
    key=f"{digest}:{want['step']}:DH7-fixed-public-pad"
    drawn,hand_seeds=proposal.bank(key+':compatible','select-compatible',16)
    other=next((w[4] for w in drawn if Counter(w[4])!=Counter(factual) and proposal.condition(w[4]) is not None),None)
    hand_groups={'factual':factual}
    if other is not None:
        hand_groups['compatible']=other
    used=set(hand_seeds)
    groups={name:[] for name in hand_groups}
    batch_statistics={name:[] for name in hand_groups}
    rule=Rollout(engine)
    for batch in range(plan['batches_per_hand']):
        for name,hand in hand_groups.items():
            check()
            worlds=proposal.bank(f'{key}:{name}:{batch}','independent-terminal',plan['worlds_per_batch'],proposal.condition(hand))
            if used.intersection(worlds[1]) or len(set(worlds[1]))!=len(worlds[1]):
                raise ValueError('Independent score banks or prior nominal streams overlap')
            used.update(worlds[1])
            for world in worlds[0]:
                material_check(world,proposal,hand)
            result=native_grid(engine,origin,token.encode('ascii'),worlds,[baseline,candidate],clone(actor),
                               task,binding,prefix,rule,None,check,hand)
            rows=[{'seed':seed,'arms':[{'terminal':arm[0],'opponent_prize':arm[1],'steps':arm[2]} for arm in pair],
                   'pure_target_reorder':False} for seed,pair in zip(worlds[1],result['panel'],strict=True)]
            groups[name].extend(rows)
            batch_statistics[name].append(paired_stats(rows))
            checkpoint({'case':subject,'batch':batch,'hand':name,'pairs':rows,
                        'unavailable_branches':result['unavailable_branches']})
    summary={name:paired_stats(rows) for name,rows in groups.items()}
    return {'case':subject,'statistics':summary,'independent_batches':batch_statistics,
            'label':effect_label(summary,plan['gap']) if len(summary)==2 else 'uncertain_missing_hand'}


def worker(params_path):
    parameters=read_json(params_path)
    plan=read_json(verify(parameters['binding']))
    for item in plan['runtime']:
        verify(item)
    cfg=read_json(verify(plan['calibration_protocol']))
    binding=read_json(verify(cfg['official_formal_binding']))
    for item in read_json(verify(cfg['native_windows_official']))['files'].values():
        verify(item)
    runtime,engine,prior=components(cfg)
    folder=params_path.parent
    mode=parameters['mode']
    rows=parameters['items']
    journal=folder/'RECORDS.jsonl'
    if mode=='source':
        from ptcg_lab.evaluate import load_official
        starter=load_official(folder)
        excluded=set(parameters['excluded'])
    def check():
        if time.time()>=parameters['deadline']-30:
            raise TimeoutError('Bound main-action worker reached its hard wall time')
    for i,item in enumerate(rows,1):
        check()
        tick=time.monotonic()
        if mode=='source':
            source=live_source(folder,item,binding,runtime,starter)
            trace=source['source_trace_sha256']
            if trace in excluded:
                raise ValueError('A full BO3 source repeats known data')
            excluded.add(trace)
            with gzip.open(verify(source['source']),'rt',encoding='utf-8') as f:
                episode=json.load(f)
            data={**source,**audit_series(source,episode)}
        else:
            banks=folder/'BANKS.jsonl'
            data=evaluate(item,runtime,binding,engine,prior,plan,check,lambda row:append_series(banks,row))
        append_series(journal,{**data,'elapsed_seconds':time.monotonic()-tick})
        atomic_json(folder/'PROGRESS.json',{'at':utcnow(),'complete':i,'target':len(rows)})
    atomic_json(folder/'RESULT.json',{'journal':ref(journal),'records':len(rows),
                                      'banks':ref(folder/'BANKS.jsonl') if (folder/'BANKS.jsonl').exists() else None})


def smoke():
    from scripts.hs4_register import AUTONOMY

    state=read_json(AUTONOMY/'state.json')
    record=read_json(STUDY/'PUBLIC_MAIN_DISCOVERY.json')
    protocol=read_json(verify(state['forward_phases']['DH6']['protocol']))
    cfg=read_json(verify(protocol['calibration_protocol']))
    binding=read_json(verify(cfg['official_formal_binding']))
    runtime,engine,prior=components(cfg)
    evidence=record['pad_mind_bend_previous_score_anchors']
    trace=next(x['source_trace_sha256'] for x in record['public_opportunity_rows'] if x['source']==evidence[0]['source'])
    row=next(x for x in record['public_opportunity_rows'] if x['source_trace_sha256']==trace)
    target=next(x for x in row['roots'] if x['step']==evidence[0]['root'])
    case={**row,'root':target}
    check_at=time.monotonic()+600
    def check():
        if time.monotonic()>check_at:
            raise TimeoutError('Historical technical fixture reached its deadline')
    banks=[]
    scored=evaluate(case,runtime,binding,engine,prior,{'gap':.025,'batches_per_hand':1,'worlds_per_batch':2},check,banks.append)
    if len(banks)!=2 or any(x['complete_worlds']!=2 for x in scored['statistics'].values()):
        raise ValueError('Historical fixture did not reproduce both native action arms')
    f=STUDY/'HISTORICAL_NATIVE_FIXTURE.json'
    if f.exists():
        raise FileExistsError(f)
    atomic_json(f,{'at':utcnow(),'development_only':True,'new_source_credit':0,'case':scored,'paired_fixture_banks':banks})
    print(ref(f),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='--smoke':
        smoke()
    else:
        worker(Path(sys.argv[1]).resolve())
