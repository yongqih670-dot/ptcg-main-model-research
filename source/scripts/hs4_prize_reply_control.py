"""Register and supervise the frozen A next-turn prize audit."""
import argparse
import json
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

STUDY=BASE/'prize-reply-20261125'
WORKER='scripts/hs4_prize_replay.py'
COMPONENT='scripts/hs4_prize_reply_component.py'


def publish(state,stage,action,started,files=()):
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
    state['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    state.update(current_phase='HS4_PRIZE_REPLY_'+stage.upper(),next_action=action)
    save(state)


def load():
    state=read_json(AUTONOMY/'state.json'); idle(state)
    return state,state['forward_phases']['HS4']['prize_reply']


def register(goal_created):
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); hs4=state['forward_phases']['HS4']
        continuity=hs4['attackcontinuity']
        if (continuity['goal']['status']!='complete' or 'prize_reply' in hs4 or not goal_created):
            raise ValueError('Need the archived continuity goal and the new active Goal')
        prior=read_json(verify(continuity['development'])); support=read_json(verify(continuity['completion_audit']))
        if prior['admitted_guard'] is not None or support['fresh_complete_source_BO3']!=3072 or support['matched_native_sources']!=192:
            raise ValueError('The prior immutable source panel differs')
        previous=read_json(verify(continuity['protocol']))
        source_archives={}; schedule={}
        for name,registry in [('initial',continuity['source_metrics']),
                              *((entry['cohort'],entry['metrics']) for entry in continuity['extra_sources'])]:
            metrics=read_json(verify(registry)); source_archives[name]=metrics['source_archive']; verify(source_archives[name])
            manifest=read_json(verify(metrics['source_manifest'])); schedule[name]=manifest['schedule']; verify(schedule[name])
        STUDY.mkdir()
        authority=STUDY/'AUTHORITY.json'
        atomic_json(authority,{'at':utcnow(),'thread_id':OWNER,'goal_created_unix':goal_created,'prior_closed':continuity['closure'],
            'scope':'Direct request to isolate the cause of underpredicted retaliation on A EndTurn, repair one evidenced cause, '
                    'independently test calibration and action selection, and run formal BO3 only if both and existing strength gates pass. '
                    'User permits prospective measured budget adjustments.'})
        protocol=STUDY/'DEVELOPMENT_AUDIT_PROTOCOL.json'
        atomic_json(protocol,{'at':utcnow(),'authority':ref(authority),'continuity_protocol':continuity['protocol'],
            'prior_development':continuity['development'],'prior_completion_audit':continuity['completion_audit'],
            'previous_census':read_json(verify(continuity['census_metrics']))['census'],
            'previous_pairs':read_json(verify(continuity['pairs_metrics']))['journal'],
            'historical_retaliation':ref(BASE/'retaliation-20261124/FINAL_DECISION.json'),
            'source_archives':source_archives,'source_schedules':schedule,'slots':192,
            'scope':'Use all previously seen 192 complete source BO3 in the offense continuation scope, one immutable root each. '
                    'Separate factual wins from non-wins, seeds and opponent-seat blocks. The 3072 original source BO3 and all descendants are development only.',
            'audit':{'worlds':8,'teacher_worlds':3,'action_limit':192,
                     'original_mechanics_seed':previous['native']['mechanics_seed']},
            'arms':['Original public sampled worlds with original seeds',
                    'Same prior conditioned on opposing current hand only, with future decks sampled',
                    'Actual current hands and full legal deck compositions, both deck orders permuted',
                    'Same actual composition with original opponent pre-shuffle draw prefix fixed offline',
                    'Actual initial zones and deck order, branch random operations still randomized'],
            'labels':'Verify native menu and public-state hashes, track first materialized RNG change separately, independently check prize window boundaries. '
                     'Classify exact factual sequence execution, action family and prize yield, including forced promotion, switch, energy attachment, legal '
                     'and chosen attacks and defender replies. Route-specific resource support is a coverage measurement and exact-positive replay is a feasibility witness.',
            'repair_gate':{'minimum_factual_positive_witness_sources':30,'minimum_opponents':4,'minimum_each_seat':8,
                           'public_prediction_parity_min':.98,'absolute_material_effect':.10,
                           'dominance':'Use blocked, paired source-level intervals. Require consistent direction across both responders for a shared cause. '
                             'Separate earliest mismatch, materialized random effects, actual-hand intervention, current-deck composition intervention, '
                             'pre-shuffle draw intervention, and reachable response failure on verified factual worlds. '
                             'A specific repair requires reproducing an identifiable action or transition mechanism with a bounded direct intervention. '
                             'Known hidden cards or future draw realizations are confined to this audit and are unavailable to candidate policies. '
                             'If competing causes remain indistinguishable or the smallest repair fails development, record why and stop.'},
            'validation_gate':{'design':'After the actual mechanism and one candidate are fixed, preregister a complete disjoint 8-opponent, two-seat native source cohort and exact size from prospective power and opportunity frequency. Freeze comparisons to original unchanged response/search and frozen A. Maintain independent source-level selection and terminal scores.',
                               'calibration_max_abs_bias':.15,'require_calibration_improvement_and_Brier':True,
                               'min_action_score_delta_on_changed':.025,'min_censor_aware_lower_95CI':0,
                               'formal_min_weighted_BO3_gain':.05},
            'bootstrap':{'bootstrap':20000,'seed':20261125986},
            'runtime':[ref(ROOT/f) for f in (WORKER,'ptcg_lab/hs4_replay_audit.py','ptcg_lab/hs4_repaired_prior.py',
                       'ptcg_lab/opponent_hand_search.py','ptcg_lab/hs4_response_policy.py','ptcg_lab/hs1_search_agent.py',
                       'ptcg_lab/hs1_replay_labels.py','scripts/hs4_pressure_probe.py','ptcg_lab/tr17_memory_agent.py')]})
        budget_file=AUTONOMY/'policy.json'; policy=read_json(budget_file); caps=policy['budget']; used=state['budget_used']
        baseline=dict(used); keys=('cpu_job_wall_hours_max','executed_research_experiments_max')
        old={key:caps[key] for key in keys}; stop=policy['stopping']
        limits={'fixture':900,'audit':5400}
        caps['cpu_job_wall_hours_max']=max(old[keys[0]],round(used['cpu_job_wall_hours']+
            caps['cpu_job_wall_hours_reserved_final']+sum(limits.values())/3600+.3,2))
        caps['executed_research_experiments_max']=max(old[keys[1]],used['executed_research_experiments']+
            stop['new_raw_research_runs_reserved_final']+1)
        allowance=STUDY/'DEVELOPMENT_BUDGET.json'
        atomic_json(allowance,{'at':utcnow(),'protocol':ref(protocol),'old':old,'new':{key:caps[key] for key in keys},
            'limits':limits,'physical_reserve_bytes':20*2**30,'additional_workspace_forecast_bytes':2**30,
            'execution':'Local one-core serial native audit. GPU excluded. CPU, GPU and raw final reserves preserved.'})
        atomic_json(budget_file,policy)
        hs4['prize_reply']={'status':'fixture_admitted','goal':{'status':'active','thread_id':OWNER,'created_unix':goal_created},
            'parent':continuity['closure'],'protocol':ref(protocol),'budget':ref(allowance),'baseline_budget_used':baseline,'runs':{}}
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n\n### 2026-11-25 对手下一回合拿奖低估复核\n\n'
                    '用户要求在同一控制器用新 Goal 追查结束回合后的拿奖预测偏差。'
                    '使用上一轮 192 个完整源 BO3 的冻结触发局面，逐步核查资源支持和合法回应。'
                    '旧来源全限开发。以实证决定是否仅修一个主因，再预注册全新来源复验。'
                    '见 [诊断预注册](activations/HS4-hand-information-20261122/prize-reply-20261125/DEVELOPMENT_AUDIT_PROTOCOL.json)。\n')
        publish(state,'fixture_admitted','Run the prebound eight-source engineering fixture',started,(authority,protocol,allowance))
        print(json.dumps({'protocol':ref(protocol),'budget':ref(allowance),'goal_created':goal_created}),flush=True)


def dispatch(mode):
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!=mode+'_admitted':
            raise ValueError('Mode lacks an admitted immutable predecessor')
        covenant=read_json(verify(phase['protocol'])); budget=read_json(verify(phase['budget']))
        for item in covenant['runtime']:
            verify(item)
        component=read_json(verify(phase['component_protocol'])) if mode=='component' else None
        if component:
            for item in component['runtime']:
                verify(item)
        policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=state['budget_used']
        limit=component['limit_seconds'] if component else budget['limits'][mode]
        raw=int(mode!='fixture'); disk=budget['additional_workspace_forecast_bytes']
        if (used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+raw>cap['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
                or used['new_workspace_artifacts_gib']+disk/2**30>cap['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free<disk+budget['physical_reserve_bytes']):
            raise ValueError('Bounded audit exceeds protected budget')
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs4-prize-reply-{mode}_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); deadline=time.time()+limit
        params=run/'PARAMETERS.json'
        atomic_json(params,{'protocol':phase['protocol'],'engineering':mode=='fixture','deadline_unix':deadline,
                            **({'component_protocol':phase['component_protocol']} if component else {})})
        ident={'run_id':rid,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),
               'job_kind':f'HS4_prize_reply_{mode}','compute_kind':'cpu','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(ident,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':ident,'parameters':ref(params),'raw':bool(raw)})
        phase.update(status=mode+'_active'); phase['runs'].setdefault(mode,[]).append(rid)
        used['executed_research_experiments']+=raw; state['research_stage']['regular_raw_runs']+=raw
        state.update(active_job=ident,active_run_id=rid,current_phase='HS4_PRIZE_REPLY_'+mode.upper()+'_ACTIVE',
                     next_action='Observe the single owned prize-response job')
        save(state); print(json.dumps(ident),flush=True)
        guard=KillOnCloseJob(); error=None; pid=None
        try:
            with (run/'worker-stdout.log').open('wb') as stdout,(run/'worker-stderr.log').open('wb') as stderr:
                child=subprocess.Popen([sys.executable,str(ROOT/(COMPONENT if component else WORKER)),str(params)],
                                       cwd=ROOT,stdout=stdout,stderr=stderr)
                pid=child.pid
                try:
                    guard.assign(pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                try:
                    if child.wait(timeout=max(1,deadline-time.time())):
                        error=f'Native {mode} worker exited {child.returncode}'
                except subprocess.TimeoutExpired:
                    guard.close(); child.wait(timeout=30); error='Worker reached the immutable hard deadline'
        except Exception as exc:
            error=str(exc)
        finally:
            guard.close()
        attempts=run/'attempts.json'
        atomic_json(attempts,[{'attempt':1,'status':'failed' if error else 'complete','counted_execution_seconds':time.monotonic()-start,
                              'worker_pid':pid,'GPU_seconds':0,'error':error}])
        if read_json(JOB_LOCK)!=ident:
            raise ValueError('Owned process identity changed')
        used['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in run.rglob('*') if p.is_file())/2**30
        phase[mode+'_attempt']=ref(attempts)
        if error:
            phase.update(status=mode+'_failed',failure=error)
        else:
            metrics=run/'METRICS_INDEX.json'; result=read_json(metrics)
            if (not result['complete'] or result['protocol']!=phase['protocol']
                    or result['source_BO3']!=(8 if mode=='fixture' else covenant['slots'])
                    or component and result.get('component_protocol')!=phase['component_protocol']):
                raise ValueError('Worker output differs from fixed scope')
            verify(result['journal'])
            phase.update(status=mode+'_archived'); phase[mode+'_metrics']=ref(metrics)
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(state,phase['status'],'Inspect the exact factual and simulated route evidence',start)
        JOB_LOCK.unlink()
        if error:
            raise RuntimeError(error)
        print(json.dumps({'mode':mode,'evidence':phase[mode+'_metrics']}),flush=True)


def accept_fixture():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='fixture_archived':
            raise ValueError('Expected a complete engineering run')
        m=read_json(verify(phase['fixture_metrics']))
        sample=[json.loads(l) for l in verify(m['journal']).read_bytes().splitlines()]
        comparisons=[]; endpoints=0
        for row in sample:
            for bank in row['arms'].values():
                if len(bank)!=8 or any(w['status']!='matched' for w in bank):
                    raise ValueError('Fixture native root or conditional support failed')
            for w in row['arms']['public']:
                for judge,result in w['responders'].items():
                    comparisons.append(result.get('prizes')==w[judge+'_prior_prizes'])
            if any(t['arm']=='exact' and t['matched']==row['factual_steps'] and t['boundary'] and
                    t['boundary']['prizes']==row['factual_prizes'] for t in row['teacher']):
                endpoints+=1
        if len(comparisons)!=128 or not all(comparisons) or endpoints<4 or len(sample)!=8:
            raise ValueError('Engineering fixture did not reproduce reference behavior')
        receipt=STUDY/'ENGINEERING_FIXTURE_ACCEPTED.json'
        atomic_json(receipt,{'at':utcnow(),'protocol':phase['protocol'],'fixture':phase['fixture_metrics'],
            'sources':len(sample),'baseline_original_prediction_agreement':sum(comparisons),
            'baseline_original_comparisons':len(comparisons),'exact_factual_boundary_replayed_in_at_least_one_seed':endpoints,
            'scope':'Engineering parity only. No new independent data or repair parameter selection.'})
        phase.update(status='audit_admitted',fixture_accepted=ref(receipt))
        publish(state,'audit_admitted','Run the fixed full 192-source replay diagnostic',started,(receipt,))
        print(json.dumps({'fixture':phase['fixture_accepted'],'boundary_replayed':endpoints}),flush=True)


def register_component():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='mechanism_evidence_ready':
            raise ValueError('The source audit must find a supported mechanism before a repair')
        d=read_json(verify(phase['diagnostics'])); cfg=read_json(verify(phase['protocol']))
        support=d['factual_positive_native_end_witnesses']; gate=cfg['repair_gate']
        m=d['calibration']['complete']['metrics']; s=d['calibration']['verified_positive_exact']['metrics']
        labels=d['public_reference_prediction_parity']; exact_miss=d['exact_witnessed_miss_attack_reach']
        origins=read_json(verify(phase['audit_metrics']))
        raw_rows=[json.loads(line) for line in verify(origins['journal']).read_bytes().splitlines()]
        positive=[r for r in raw_rows if r['factual_prizes']>0]
        necessary=[{t['family'] for t in r['factual_timeline'] if t['side']==1-r['candidate_seat']} for r in positive]
        retreat_attach=sum({'retreat','attach'} <= x for x in necessary)
        if (support['unique_source_BO3']<gate['minimum_factual_positive_witness_sources']
                or min(support['by_seat'].values())<gate['minimum_each_seat']
                or len(support['by_opponent'])<gate['minimum_opponents']
                or labels['equal']/sum(labels.values())<gate['public_prediction_parity_min']
                or min(m['fact']['point']-m[f'exact/{j}']['point'] for j in ('old','rule'))<gate['absolute_material_effect']
                or not all(s[f'exact_witness/{j}/hit']['CI95'][1]<.5 and
                    exact_miss[j]['factual_attack_menu_never_reached']>.5*sum(exact_miss[j].values()) for j in ('old','rule'))
                or retreat_attach<30):
            raise ValueError('No shared retreat-route failure satisfies the cause admission evidence')
        receipt=STUDY/'COMPONENT_PROTOCOL.json'; limit=2400
        policy_path=AUTONOMY/'policy.json'; policy=read_json(policy_path); cap=policy['budget']; used=state['budget_used']
        earlier={key:cap[key] for key in ('cpu_job_wall_hours_max','executed_research_experiments_max')}
        cap['cpu_job_wall_hours_max']=max(earlier['cpu_job_wall_hours_max'],round(
            used['cpu_job_wall_hours']+cap['cpu_job_wall_hours_reserved_final']+limit/3600+.25,2))
        cap['executed_research_experiments_max']=max(earlier['executed_research_experiments_max'],
            used['executed_research_experiments']+policy['stopping']['new_raw_research_runs_reserved_final']+1)
        atomic_json(receipt,{'at':utcnow(),'audit_protocol':phase['protocol'],'mechanism_evidence':phase['diagnostics'],
            'replay_audit':phase['audit_metrics'],
            'scientific_variable':'In the opponent next-turn response only, permit a deterministic legal retreat-to-attack path, '
                'with at most one visible legal basic-energy attachment beforehand. Keep the old responder for all other choices. '
                'Judge unavailable public attack paths through the original policies. Genuine legality is confirmed from menus for '
                'attachment, retreat, switch target, and actual attack. The attack has to be visibly lethal by the fixed printed-damage proxy. '
                'No actual hidden field, future draw access, opponent model weight fitting, or deck adjustment enters the candidate.',
            'evidence':{'fully_replayed_positive_BO3':support,'positive_literal_retreat_and_attachment':retreat_attach,
                        'positive_sources':len(positive),'exact_witnessed_misses':exact_miss},
            'paired_development':'One candidate over each frozen response, same matched 192 source BO3, same eight public worlds and seeds; baseline '
                'measured from the full diagnostic parity. Bootstrap whole sources. Independently compare after freezing if the route is actually '
                'executed across sources and increases short-horizon valid prizes. The absolute calibration and terminal win gates apply to the new holdout.',
            'admission':{'minimum_patch_sources':12,'minimum_patch_seats':4,'minimum_patch_opponents':3,
                         'minimum_mixed_prediction_increase':.025,'minimum_nonnegative_each_responder_point_gain':0.},
            'limit_seconds':limit,'budget_before':earlier,'budget_after':{key:cap[key] for key in earlier},
            'runtime':[ref(ROOT/f) for f in (COMPONENT,'ptcg_lab/hs4_prize_response.py','ptcg_lab/hs4_attack_continuity.py',WORKER)]})
        atomic_json(policy_path,policy)
        phase.update(status='component_admitted',component_protocol=ref(receipt))
        publish(state,'component_admitted','Run the single public legal retreat-attack route comparison',began,(receipt,))
        print(json.dumps({'component':phase['component_protocol'],'witnessed':support['unique_source_BO3'],
                          'positive_retreat_attach':retreat_attach}),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('register','fixture','accept-fixture','audit','register-component','component'))
    cli.add_argument('--goal-created',type=int); args=cli.parse_args()
    if args.mode=='register':
        register(args.goal_created)
    elif args.mode=='accept-fixture':
        accept_fixture()
    elif args.mode=='register-component':
        register_component()
    else:
        dispatch(args.mode)
