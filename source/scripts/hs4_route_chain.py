"""Separate missing public resources, native route execution, and threshold response."""
from collections import Counter
from contextlib import ExitStack
import argparse
import inspect
import json
import os
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,append_series,read_json,utcnow
from scripts.hs4_register import AUTONOMY,BASE,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle
from scripts import hs4_joint_prize_audit as runner

STUDY=BASE/'route-chain-20261127'


def rows(ref_):
    return [json.loads(l) for l in verify(ref_).read_bytes().splitlines()]


def load():
    s=read_json(AUTONOMY/'state.json'); idle(s)
    return s,s['forward_phases']['HS4']['route_chain']


def publish(s,tag,action,start,files=()):
    s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
    s['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in files)/2**30
    s.update(current_phase='HS4_ROUTE_CHAIN_'+tag.upper(),next_action=action)
    save(s)


def register(created):
    start=time.monotonic()
    with exclusive(LOCK):
        s=read_json(AUTONOMY/'state.json'); idle(s); h=s['forward_phases']['HS4']; prev=h['joint_prize']
        if 'route_chain' in h or prev['goal']['status']!='complete':
            raise ValueError('The previous goal must be sealed')
        plan=read_json(verify(prev['blind_protocol'])); prior=read_json(verify(plan['audit_protocol']))
        used=s['budget_used']; counts=Counter(); subjects=[]; blocks=[]
        forbidden=set(read_json(verify(plan['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
        for src,pair in zip(prev['source_metrics'],prev['blind_pair_metrics'],strict=True):
            m=read_json(verify(src['metrics'])); pm=read_json(verify(pair)); manifest=read_json(verify(m['source_manifest']))
            outcomes={r['source_SHA256']:r for r in rows(pm['journal'])}
            for r in rows(pm['census']):
                forbidden.update((r['source_SHA256'],r['public_trajectory_SHA256']))
                if not r['selected']:
                    continue
                x=outcomes.pop(r['source_SHA256']); n=x['native']; probability=n['probability']['corrected']
                if any(v not in (0,1) for vs in probability.values() for v in vs):
                    raise ValueError('Missing probability labels')
                code='hard' if x['factual_prizes'] and not any(v for vs in probability.values() for v in vs) else 'positive' if x['factual_prizes'] else 'negative'
                counts[code]+=1
                subjects.append({**r,'class':code,'factual_prizes':x['factual_prizes'],'retreat_base':n['choice']['prior']})
            if outcomes:
                raise ValueError('Unbound cases')
            blocks.append({'cohort':src['cohort'],'archive':m['source_archive'],'schedule':manifest['schedule'],
                           'pairs':pm['journal'],'census':pm['census']})
        if len(subjects)!=448:
            raise ValueError('Historical source count differs')
        STUDY.mkdir()
        inv=STUDY/'DEVELOPMENT_SOURCES.json'; exclusion=STUDY/'EXCLUSIONS.json'; prot=STUDY/'DIAGNOSIS_PROTOCOL.json'
        atomic_json(inv,{'at':utcnow(),'subjects':subjects,'blocks':blocks,'counts':dict(counts),'source_BO3':7168})
        atomic_json(exclusion,{'whole_source_and_trajectory_sha256':sorted(forbidden),'at':utcnow()})
        runtime=[ref(ROOT/f) for f in ('scripts/hs4_route_chain.py','scripts/hs4_joint_prize_audit.py',
            'scripts/hs4_residual_prize_audit.py','scripts/hs4_prize_reply_component.py','scripts/hs4_prize_replay.py',
            'ptcg_lab/hs4_dragapult_evolution_response.py','ptcg_lab/hs4_prize_response.py')]
        atomic_json(prot,{'at':utcnow(),'authority':{'goal_created':created,'thread':OWNER,'user_direct':True},
            'prior_closure':prev['archive'],'prior_independent_protocol':prev['blind_protocol'],
            'continuity_protocol':prior['continuity_protocol'],'development_inventory':ref(inv),
            'fresh_exclusion_index':ref(exclusion),'fixed_retreat_search':plan['search'],
            'audit':{**prior['audit'],'exact_seeds':8},'runtime':runtime,
            'procedure':'Use all 448 prior roots, including remaining double misses and positive/negative controls. '
              'Reproduce retreat public calibration, then independently reproduce evolution-response public calibration. '
              'Record factual route resource coverage and condition only the actual current hand with future unknown draws. '
              'Exact private worlds and recorded prefixes are restricted to offline native legal route witnesses. '
              'Resource support alone does not establish absence of alternative legal routes. '
              'Do not conflate successful factual-prefix interventions with autonomous live response. '
              'Compare source-matched prize repair to the retreat search actual edge and threshold before admitting one candidate.',
            'independent_gates':plan['thresholds'],'joint_gate':'Require same-source factual prize recovery and actual retreat-selection disagreement '
              'in a fixed public-world screen before new independent evaluation. Then require calibrated bias within 15 points, improved Brier, '
              'positive conservative incremental selection CI and +2.5 points, and inherited source/opponent/seat coverage. '
              'If no candidate passes development, archive the three failure mechanisms and stop.'})
        policy=read_json(AUTONOMY/'policy.json'); before=dict(policy['budget'])
        policy['budget']['executed_research_experiments_max']=max(before['executed_research_experiments_max'],
            used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final'])
        atomic_json(AUTONOMY/'policy.json',policy)
        h['route_chain']={'status':'audit_admitted','goal':{'status':'active','created_unix':created,'thread_id':OWNER},
            'protocol':ref(prot),'runs':{},'audit_seconds':5400,'baseline_budget':dict(used)}
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n\n### 2026-11-27 资源、合法路线与选招阈值联合审计\n\n用户授权新 Goal。最新 7,168 场转开发，448 个触发来源整体审计，旧来源指纹全部隔离。见 route-chain-20261127/DIAGNOSIS_PROTOCOL.json。\n')
        publish(s,'audit_admitted','Run the full historical causal chain audit',start,(inv,exclusion,prot))
        print(json.dumps({'protocol':ref(prot),'counts':dict(counts)}),flush=True)


def worker(path):
    import torch
    from scripts.hs4_pressure_probe import load_models
    from scripts.hs4_residual_prize_audit import run_source
    from scripts.hs4_prize_reply_component import root_actor
    from scripts.hs4_prize_replay import fact_line,root_resources,policy_path
    from ptcg_lab.hs4_dragapult_evolution_response import DragapultEvolutionResponse
    from ptcg_lab.hs4_prize_response import RetreatAttackResponse
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.hs4_replay_audit import exact_world
    torch.set_num_threads(1)
    p=read_json(path); cfg=read_json(verify(p['protocol']))
    for item in cfg['runtime']:
        verify(item)
    prev=read_json(verify(cfg['prior_independent_protocol'])); inv=read_json(verify(cfg['development_inventory']))
    cont=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
    assets=load_models(cont,roster,roster['windows_native']); repair,spec,engine,_,learned=assets; shared=[]
    old={r['source_SHA256']:r for b in inv['blocks'] for r in rows(b['pairs'])}
    output=path.parent/'CHAIN_AUDIT.jsonl'; output.touch(exist_ok=False); parity=Counter()
    def check():
        if time.time()>=p['deadline_unix']-60:
            raise TimeoutError('Fixed historical audit reached time reserve')
    with ExitStack() as stack:
        zips={b['cohort']:stack.enter_context(ZipFile(verify(b['archive']))) for b in inv['blocks']}
        seeds={b['cohort']:read_json(verify(b['schedule']))['policy_seed'] for b in inv['blocks']}
        for i,row in enumerate(inv['subjects'],1):
            c=row['cohort']; previous=old[row['source_SHA256']]
            expected={**previous,'class':row['class'],'native':{'probability':{'corrected':previous['native']['probability']['prior']}}}
            audit=run_source(zips[c],row,expected,cfg['audit'],cfg['fixed_retreat_search'],roster,assets,seeds[c],shared,check)
            d,replay,aligned,index,view,token,first,deck,base,belief=root_actor(zips[c],row,roster,spec,seeds[c],shared,check)
            try:
                line,truth,labels=fact_line(replay,aligned,index); other=1-row['candidate_seat']
                required,draws,events=root_resources(line,truth,other)
                proposal=repair.proposal(belief,view,deck)
                key=f'calibration:{prev["search"]["rng"]["calibration"]}:{row["selected"]["public_sha256"]}'
                public,rs=proposal.bank(key,'score-calibration',8)
                actual=[card['id'] for card in truth['players'][other]['hand']]
                condition=proposal.condition(actual)
                banks={'public':public,'actual_hand':proposal.bank(key,'score-calibration',8,condition)[0] if condition else [],
                       'exact':[exact_world(view,truth)]*8}
                intervention={}
                for mode,worlds in banks.items():
                    if row['class']=='negative' and mode!='public':
                        continue
                    values={j:[] for j in ('old','rule')}
                    for k,w in enumerate(worlds):
                        check()
                        try:
                            start=engine.begin(token.encode('ascii'),w)
                            for j,parent in (('old',learned),('rule',Rollout(engine))):
                                response=DragapultEvolutionResponse(RetreatAttackResponse(parent,engine.cards,engine.attacks),engine.cards,engine.attacks)
                                result=policy_path(engine,start,view,other,first,response,base,rs[k],cfg['audit'],check)
                                hit=int(result['prizes']>0) if result['status']=='complete' else None
                                values[j].append(hit)
                                if mode=='public':
                                    parity['equal' if hit==previous['native']['probability']['corrected'][j][k] else 'mismatch']+=1
                        finally:
                            engine.end()
                    intervention[mode]=values
                support={'cards_used_from_initial_hand':dict(required),'supported_public_worlds':sum(not(required-Counter(w[4])) for w in public),
                    'total_worlds':len(public),'current_hand_condition_possible':condition is not None,'pre_shuffle_factual_draws':len(draws)}
                append_series(output,{**audit,'evolution_interventions':intervention,'route_resources':support,
                    'baseline_search':previous['native']['choice'],'public_evolution_prediction_matches':parity.get('mismatch',0)==0})
            finally:
                base.close()
            if i==1 or i%8==0 or i==len(inv['subjects']):
                atomic_json(path.parent/'progress.json',{'at':utcnow(),'stage':'resource_route_threshold_audit','completed':i,
                    'target':len(inv['subjects']),'evolution_prediction_parity':dict(parity)})
    atomic_json(path.parent/'METRICS_INDEX.json',{'at':utcnow(),'protocol':p['protocol'],'complete':True,
        'source_BO3':len(inv['subjects']),'journal':ref(output),'evolution_parity':dict(parity)})


def dispatch(mode):
    # Reuse the authenticated finite supervisor, with this study's complete cohort size.
    runner.load=load; runner.publish=publish; runner.OWN=Path(__file__)
    text=inspect.getsource(runner.dispatch).replace('result[\'source_BO3\']!=162',
        'result[\'source_BO3\']!=len(read_json(verify(read_json(verify(p["protocol"]))["development_inventory"]))["subjects"])')
    scope=dict(runner.__dict__); exec(compile(text,str(Path(__file__)), 'exec'),scope)
    scope['dispatch'](mode)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__); cli.add_argument('mode',choices=('register','audit','audit-worker','screen'))
    cli.add_argument('argument',nargs='?'); args=cli.parse_args()
    if args.mode=='register':
        register(int(args.argument))
    elif args.mode=='audit-worker':
        worker(Path(args.argument).resolve())
    else:
        dispatch(args.mode)
