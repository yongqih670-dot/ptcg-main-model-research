"""Run the next-turn residual prize study as the sole local controller."""
import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_register import AUTONOMY,BASE,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle

STUDY=BASE/'residual-prize-20261125'
WORKER='scripts/hs4_residual_prize_audit.py'
COMPONENT='scripts/hs4_residual_prize_component.py'


def load():
    state=read_json(AUTONOMY/'state.json'); idle(state)
    return state,state['forward_phases']['HS4']['residual_prize']


def publish(state,tag,action,start,files=()):
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
    state['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    state.update(current_phase='HS4_RESIDUAL_PRIZE_'+tag.upper(),next_action=action)
    save(state)


def register(created):
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); hs=state['forward_phases']['HS4']; prev=hs['prize_reply']
        if 'residual_prize' in hs or prev['goal']['status']!='complete' or prev['status']!='closed_blind_not_admitted':
            raise ValueError('Expected the complete archived prior goal')
        source=read_json(verify(prev['blind_result']))
        if source['source_BO3']!=3072 or source['paired_trigger_BO3']!=181 or source['formal_BO3']:
            raise ValueError('Prior normalized scope differs')
        preceding=read_json(verify(prev['blind_protocol']))
        older=set(read_json(verify(preceding['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
        paired_count=Counter(); by_class=Counter(); subjects=[]; blocks=[]; sha=set(); trajectory=set()
        for pair_binding,collected in zip(prev['blind_pair_metrics'],prev['source_metrics'],strict=True):
            paired=read_json(verify(pair_binding)); whole=read_json(verify(collected['metrics'])); cohort=collected['cohort']
            manifest=read_json(verify(whole['source_manifest'])); verify(manifest['schedule'])
            trace={r['source_SHA256']:r for r in map(json.loads,verify(paired['journal']).read_bytes().splitlines())}
            census=[r for r in map(json.loads,verify(paired['census']).read_bytes().splitlines())]
            if len(census)!=1024 or any(r['duplicate'] for r in census) or whole['transport_failures']:
                raise ValueError('A prior independent cohort is incomplete')
            for r in census:
                key=r['source_SHA256']; tr=r['public_trajectory_SHA256']
                if key in sha or tr in trajectory or key in older or tr in older or r['cohort']!=cohort:
                    raise ValueError('Prior study BO3 independence differs')
                sha.add(key); trajectory.add(tr)
                if not r['selected']:
                    continue
                m=trace.pop(key); q=m['native']['probability']['corrected']
                if (len(q['old'])!=8 or len(q['rule'])!=8 or any(v is None for bank in q.values() for v in bank)
                        or not m['native']['rng_streams_disjoint']):
                    raise ValueError('The miss classification needs both exact eight-world reference banks')
                code='factual_negative' if not m['factual_prizes'] else 'other_factual_positive' if any(
                    v for bank in q.values() for v in bank) else 'unanimous_miss'
                subjects.append({**r,'class':code})
                paired_count[code]+=1
                by_class[(code,r['opponent_id'],r['candidate_seat'])]+=1
            if trace:
                raise ValueError('Historical trace entries lack a registered full-series source')
            blocks.append({'cohort':cohort,'archive':whole['source_archive'],'schedule':manifest['schedule'],
                           'old_pairs':paired['journal'],'old_census':paired['census']})
        if paired_count!={'unanimous_miss':22,'other_factual_positive':59,'factual_negative':100} or len(sha)!=3072:
            raise ValueError('Observed complete source counts differ from the request')
        STUDY.mkdir()
        inputs=STUDY/'DEVELOPMENT_SOURCES.json'; exclusion=STUDY/'FRESH_EXCLUSION_INDEX.json'
        authority=STUDY/'AUTHORITY.json'; protocol=STUDY/'LEGAL_ROUTE_PREREGISTRATION.json'
        atomic_json(inputs,{'at':utcnow(),'historical_predecessor':prev['archive'],'historical_result':prev['blind_result'],
            'complete_source_BO3':len(sha),'counts':dict(paired_count),
            'opponent_and_seat_counts':[{'class':code,'opponent':opp,'seat':seat,'BO3':n} for (code,opp,seat),n in sorted(by_class.items())],
            'subjects':subjects,'blocks':blocks})
        atomic_json(exclusion,{'at':utcnow(),'whole_source_and_trajectory_sha256':sorted(older|sha|trajectory),
            'added_prior_independent_BO3':len(sha),'development_only':ref(inputs)})
        atomic_json(authority,{'at':utcnow(),'thread_id':OWNER,'created_unix':created,'direct_side_thread':'00000000-0000-0000-0000-d89bdb8d19f3',
            'scope':'Delegated directly after user authorization. Execute one evidence-supported legal response repair and an independent paired evaluation. '
                    'Prospectively adjust required CPU/raw/storage allowance while preserving final and physical reserves.'})
        atomic_json(protocol,{'at':utcnow(),'authority':ref(authority),'previous_closure':prev['archive'],
            'continuity_protocol':read_json(verify(prev['protocol']))['continuity_protocol'],'prior_independent_protocol':prev['blind_protocol'],
            'prior_component_protocol':prev['component_protocol'],'development_inventory':ref(inputs),'fresh_exclusion_index':ref(exclusion),
            'audit':{'exact_seeds':4,'action_limit':192,'probe_families':['gust','attach','retreat','evolve','ability','attack','other_play',
                'energy_effect','search','switch_target','deck_search_target','attachment_target']},
            'method':'Reproduce the exact eight hidden-information-limited public worlds from both preceding retreat-enabled parents. '
                'Recompute factual prizes from the official turn boundary. On isolated exact-card and exact-order worlds, require the original '
                'ordered legal menus and visible state to reconcile. Trace first corrected-responder choices, and find the first differing choice '
                'of each named action family. With an identical verified preceding factual prefix, replace one decision and measure legal prize '
                'gain against the corrected parent’s action at that exact instant. This estimates local opportunities, not live access to the '
                'teacher prefix. Separate observed RNG mismatches and factual label status. Count supports once per full series and report '
                'positive/no-prize sources independently. Inspect all 181 archived triggered sources.',
            'decision':'Pick at most one response mechanism, prioritizing successful verified interventions and support across '
                'independent source BO3, multiple opponents, and both seats. Inspect literal card/attack/target signatures to avoid '
                'lumping unrelated routes. A meaningful candidate must make sense using only current actor-observable resources and '
                'legal actions, and show a same-public-world mechanical improvement or defensible local route improvement. '
                'Retain the existing retreat response as parent. Freeze any new candidate before generating fresh independent sources.',
            'independent_gates':preceding['thresholds'],'formal_minimum_weighted_BO3_gain':.05,
            'runtime':[ref(ROOT/f) for f in (WORKER,'ptcg_lab/hs4_prize_response.py','ptcg_lab/hs4_replay_audit.py',
                'scripts/hs4_prize_replay.py','scripts/hs4_prize_reply_component.py','scripts/hs4_prize_reply_validation.py')]})
        allowance=STUDY/'AUDIT_BUDGET.json'; limit=5400
        ppath=AUTONOMY/'policy.json'; policy=read_json(ppath); cap=policy['budget']; used=state['budget_used']
        keys=('cpu_job_wall_hours_max','executed_research_experiments_max')
        old={k:cap[k] for k in keys}
        cap[keys[0]]=max(old[keys[0]],ceil((used['cpu_job_wall_hours']+cap['cpu_job_wall_hours_reserved_final']+limit/3600+.2)*100)/100)
        cap[keys[1]]=max(old[keys[1]],used['executed_research_experiments']+policy['stopping']['new_raw_research_runs_reserved_final']+1)
        atomic_json(allowance,{'at':utcnow(),'protocol':ref(protocol),'limit_seconds':limit,'old':old,'new':{k:cap[k] for k in keys},
            'forecast_bytes':2**30,'physical_reserve_bytes':20*2**30,'GPU':0})
        atomic_json(ppath,policy)
        hs['residual_prize']={'status':'audit_admitted','goal':{'status':'active','thread_id':OWNER,'created_unix':created},
            'previous':prev['archive'],'protocol':ref(protocol),'budget':ref(allowance),'baseline_budget':dict(used),'runs':{}}
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n\n### 2026-11-25 修复撤退后的拿奖低估复核\n\n'
                    '同一控制器新 Goal，冻结已有撤退回应。旧留出新转开发，共 181 个触发源 BO3，'
                    '包含两套回应均漏判 22 场、其余正例 59 场和负例 100 场。'
                    '真实路线逐步原生核验与公平独立复验相隔离。'
                    '见 [样本清单](activations/HS4-hand-information-20261122/residual-prize-20261125/DEVELOPMENT_SOURCES.json) '
                    '和 [诊断预注册](activations/HS4-hand-information-20261122/residual-prize-20261125/LEGAL_ROUTE_PREREGISTRATION.json)。\n')
        publish(state,'audit_admitted','Start the owned, preregistered legal route audit',began,(inputs,exclusion,authority,protocol,allowance))
        print(json.dumps({'protocol':ref(protocol),'inventory':ref(inputs),'counts':dict(paired_count)}),flush=True)


def register_component():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='legal_evidence_ready':
            raise ValueError('Require registered native evidence before implementing one response mechanism')
        evidence=read_json(verify(p['legal_evidence']))
        if evidence['verified_prefix_families_ranked'][0]['family']!='switch_target':
            raise ValueError('Own switch is not the top verified family')
        audit=read_json(verify(p['audit']))
        cont=read_json(verify(read_json(verify(p['protocol']))['continuity_protocol']))
        cards={r['cardId']:r for r in read_json(verify(cont['card_metadata']))['cards']}
        witness={}
        for row in map(json.loads,verify(audit['journal']).read_bytes().splitlines()):
            routes=set()
            for w in row['teacher']:
                for family,outcomes in w['one_step_tests'].items():
                    for test in outcomes.values():
                        a,b=test['compared_action_only']
                        if a!=0 or not b:
                            continue
                        for opt in test['factual']['action']:
                            if family=='switch_target' and opt.get('target_side')==0:
                                routes.add('own_switch_prompt')
                            if family=='other_play' and cards.get(opt.get('played'),{}).get('name')=='Switch':
                                routes.add('play_Switch_item')
            if routes:
                witness[row['source_SHA256']]={'class':row['class'],'opponent':row['opponent_id'],
                    'seat':row['candidate_seat'],'witnessed':sorted(routes)}
        if len(witness)<6 or len({r['opponent'] for r in witness.values()})<2 or {r['seat'] for r in witness.values()}!={0,1}:
            raise ValueError('The own-switch mechanism lacks repeated and seat-balanced legal witnesses')
        allowance=2100; path=STUDY/'SWITCH_COMPONENT_PROTOCOL.json'
        policy_path=AUTONOMY/'policy.json'; policy=read_json(policy_path); cap=policy['budget']; used=s['budget_used']
        keys=('cpu_job_wall_hours_max','executed_research_experiments_max'); old={k:cap[k] for k in keys}
        cap[keys[0]]=max(old[keys[0]],ceil((used['cpu_job_wall_hours']+cap['cpu_job_wall_hours_reserved_final']+allowance/3600+.2)*100)/100)
        cap[keys[1]]=max(old[keys[1]],used['executed_research_experiments']+policy['stopping']['new_raw_research_runs_reserved_final']+1)
        atomic_json(path,{'at':utcnow(),'diagnosis':p['legal_evidence'],'audit':p['audit'],'protocol':p['protocol'],'only_mechanism':
            'Complete an own-side switch into a typed-energy-ready, visibly lethal attack. Act only at a legal Switch item action '
            'or an already-open own-only switch target prompt; if the previous retreat responder has an active plan, let it finish. '
            'Keep the two underlying parents, opponent-targeting decisions, proposals, actor A, and other rollout settings intact. '
            'The candidate reads only acting-side visible input. It confirms the switched attacker and exact attack in the real legal menu.',
            'legal_rescue_sources':witness,'full_development_sources':181,'limit_seconds':allowance,
            'precheck':'Use all 181 previously opened triggered roots, identical original 8 public worlds and both retreat baseline rollouts. '
                    'Confirm legal execution on multiple independent sources and both sides and report positive and negative strata. '
                    'This check qualifies the mechanism, leaving all statistical gates to the new independent complete BO3 sources.',
            'mechanical_minimum':{'sources':6,'seats':2,'opponents':2},'budget_before':old,'budget_after':{k:cap[k] for k in keys},
            'runtime':[ref(ROOT/f) for f in (COMPONENT,'ptcg_lab/hs4_switch_prize_response.py','ptcg_lab/hs4_prize_response.py',
                'scripts/hs4_prize_reply_component.py','scripts/hs4_prize_replay.py')]})
        atomic_json(policy_path,policy)
        p.update(status='component_admitted',component_protocol=ref(path))
        publish(s,p['status'],'Run the one frozen own-side Switch mechanism on the full development panel',began,(path,))
        print(json.dumps({'component':p['component_protocol'],'repeated_mechanism_sources':len(witness)}),flush=True)


def run_development(mode):
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!=mode+'_admitted':
            raise ValueError('Expected the frozen auditing scope')
        cfg=read_json(verify(phase['protocol']))
        for item in cfg['runtime']:
            verify(item)
        candidate=read_json(verify(phase['component_protocol'])) if mode=='component' else None
        if candidate:
            for item in candidate['runtime']:
                verify(item)
        contract=read_json(verify(phase['budget']))
        limit=candidate['limit_seconds'] if candidate else contract['limit_seconds']
        policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=state['budget_used']
        if (used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1>cap['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
                or used['new_workspace_artifacts_gib']+contract['forecast_bytes']/2**30>cap['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free<contract['physical_reserve_bytes']+contract['forecast_bytes']):
            raise ValueError('The bounded audit violates reserved resources')
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs4-residual-prize-{mode}_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); deadline=time.time()+limit
        params=run/'PARAMETERS.json'; atomic_json(params,{'protocol':phase['protocol'],'deadline_unix':deadline,
            **({'component':phase['component_protocol']} if candidate else {})})
        identity={'run_id':rid,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),'job_kind':'HS4_residual_prize_'+mode,
                  'compute_kind':'cpu','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'parameters':ref(params)})
        phase.update(status=mode+'_active'); phase['runs'].setdefault(mode,[]).append(rid)
        used['executed_research_experiments']+=1; state['research_stage']['regular_raw_runs']+=1
        state.update(current_phase='HS4_RESIDUAL_PRIZE_'+mode.upper()+'_ACTIVE',active_run_id=rid,active_job=identity,
                     next_action='Observe the sole residual prize response task')
        save(state); print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob(); error=None; pid=None
        try:
            with (run/'worker-stdout.log').open('wb') as out,(run/'worker-stderr.log').open('wb') as err:
                child=subprocess.Popen([sys.executable,str(ROOT/(COMPONENT if candidate else WORKER)),str(params)],
                                       cwd=ROOT,stdout=out,stderr=err)
                pid=child.pid
                try:
                    guard.assign(pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                try:
                    if child.wait(timeout=max(1,deadline-time.time())):
                        error=f'Legal trace worker exited {child.returncode}'
                except subprocess.TimeoutExpired:
                    guard.close(); child.wait(timeout=30); error='Audit hit its fixed time ceiling'
        except Exception as exc:
            error=str(exc)
        finally:
            guard.close()
        attempts=run/'attempts.json'
        atomic_json(attempts,[{'attempt':1,'status':'failed' if error else 'complete','counted_execution_seconds':time.monotonic()-began,
                              'worker_pid':pid,'GPU_seconds':0,'error':error}])
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('The exact audit job lease was replaced')
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in run.rglob('*') if f.is_file())/2**30
        phase[mode+'_attempt']=ref(attempts)
        if error:
            phase.update(status=mode+'_failed',error=error)
        else:
            m=ref(run/'METRICS_INDEX.json'); result=read_json(verify(m))
            if result['protocol']!=phase['protocol'] or not result['complete'] or result['source_BO3']!=181 or (
                    candidate and result['component']!=phase['component_protocol']):
                raise ValueError('Audit did not complete the frozen development panel')
            phase.update(status=mode+'_archived'); phase[mode]=m
        state.update(active_run_id=None,active_job=None,last_run_id=rid)
        publish(state,phase['status'],'Use the verified legal route and intervention record',began)
        JOB_LOCK.unlink()
        if error:
            raise RuntimeError(error)
        print(json.dumps(phase[mode]),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('mode',choices=('register','audit','register-component','component'))
    parser.add_argument('--goal-created',type=int); options=parser.parse_args()
    if options.mode=='register':
        if not options.goal_created:
            raise ValueError('The new active Goal creation receipt is required')
        register(options.goal_created)
    elif options.mode=='register-component':
        register_component()
    else:
        run_development(options.mode)
