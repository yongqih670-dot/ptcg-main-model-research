"""Register and run the prospective sustained-attack study."""
import argparse
from collections import Counter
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

STUDY=BASE/'attack-continuity-20261124'
SOURCE_WORKER='scripts/hs4_attack_continuity_source.py'


def load():
    s=read_json(AUTONOMY/'state.json'); idle(s)
    return s,s['forward_phases']['HS4']['attackcontinuity']


def publish(s,tag,action,start,files):
    s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
    s['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    s.update(current_phase='HS4_ATTACKCONTINUITY_'+tag,next_action=action)
    save(s)


def register(created):
    start=time.monotonic()
    with exclusive(LOCK):
        s=read_json(AUTONOMY/'state.json'); idle(s); h=s['forward_phases']['HS4']
        if 'attackcontinuity' in h or h['attackfollow']['goal']['status']!='complete':
            raise ValueError('The just-completed attack follow-up is required')
        follow=h['attackfollow']; attack=h['attack']
        close=read_json(verify(follow['archive'])); d=read_json(verify(follow['development']))
        independent=read_json(verify(follow['independent_result'])); recent=read_json(verify(follow['independent_metrics']))
        earlier=read_json(verify(attack['holdout_metrics'])); prior=read_json(verify(follow['independent_protocol']))
        parent=read_json(verify(attack['protocol']))
        if (close['official_BO3'] or independent['passed'] or (independent['source_BO3'],independent['paired_BO3'],independent['changed_sources'])!=(768,58,43)
                or d['original_parity_fraction']!=1.0 or recent['status_counts']!={'complete':464}
                or earlier['source_count']!=1024 or earlier['scored_count']!=68):
            raise ValueError('Unexpected source or parent decision')
        known=set(read_json(verify(prior['exclusion_index']))['keys'])
        earlier_roots={r['source_SHA256'] for r in map(json.loads,verify(earlier['pair_journal']).read_bytes().splitlines())}
        recent_roots={r['source_SHA256'] for r in map(json.loads,verify(recent['route_journal']).read_bytes().splitlines())}
        if len(earlier_roots)!=68 or len(recent_roots)!=58 or earlier_roots&recent_roots:
            raise ValueError('Old whole-source development rows are not disjoint')
        for row in map(json.loads,verify(recent['census']).read_bytes().splitlines()):
            if row['duplicate']:
                raise ValueError('Old held-out duplicates must be excluded')
            known.update((row['source_SHA256'],row['public_trajectory_SHA256']))
        STUDY.mkdir()
        auth=STUDY/'AUTHORITY.json'; inventory=STUDY/'REUSE_INVENTORY.json'; exclusions=STUDY/'HISTORICAL_EXCLUSIONS.json'
        atomic_json(auth,{'at':utcnow(),'controller':OWNER,'source_thread':'00000000-0000-0000-0000-d89bdb8d19f3',
            'goal_created_unix':created,'prior_closed':follow['archive'],
            'scope':'Directly delegated sole-controller attack-continuation experiment. Evidence-gated one public repair. User permits more complete training/evaluation sources with usual ownership and final reserves.'})
        manifest=read_json(verify(parent['fresh_schedule']))
        frozen=manifest['A']; model={'path':frozen['path']+'/model.pt','sha256':frozen['model_sha256']}
        verify(model)
        roster=read_json(verify(parent['source_roster']))
        assert len(manifest['opponents'])==8 and manifest['A']['model_sha256']==roster['A']['model_sha256']
        atomic_json(inventory,{'at':utcnow(),'authority':ref(auth),'freeze_A':model,'A_deck':ref(ROOT/frozen['path']/'deck.csv'),
            'development_only':[
                {'label':'previous_Linux_attack','complete_BO3':1024,'paired_source_BO3':68,'official':attack['source_metrics'],
                 'archive':attack['fresh_source_archive'],'panel':earlier['fixed_panel'],'native_pairs':earlier['pair_journal'],
                 'same_platform_causal_replay':follow['routes']},
                {'label':'previous_Windows_attack_followup','complete_BO3':768,'paired_source_BO3':58,'official':follow['independent_metrics'],
                 'archive':recent['source_archive'],'panel':recent['panel'],'native_pairs':recent['route_journal']}],
            'old_triggers_unweighted':[68/1024,58/768],
            'initial_expected_unique_triggers_at_2048':[136,155],
            'observed_prior_guard_changed_sources':43,'scope_limit':'Historical development diagnosis only; exclude all whole-source fingerprints and derived worlds from new development, blind and formal.',
            'prior_final_readouts':{'guard_change_score':independent['changed_root_estimands']['mixed'],
                'guard_conservative_CI95':independent['changed_conservative_CI95'],
                'rule_following_A_effect':independent['mechanism']['terminal_contrasts']['own_next_A_effect_after_rule']},
            'Windows_native':roster['windows_native'],'Linux_native':roster['linux_native'],
            'card_metadata':parent['card_metadata'],'old_responder':parent['response_model'],
            'past_cost':s['budget_used'],'observed_local_free_bytes':shutil.disk_usage(ROOT).free,
            'prior_768_local_cost':follow['independent_attempt']})
        atomic_json(exclusions,{'at':utcnow(),'previous_exclusion_index':prior['exclusion_index'],
            'extra_census':recent['census'],'keys':sorted(known)})
        schedule=STUDY/'DEVELOPMENT_2048_SCHEDULE.json'
        atomic_json(schedule,{**manifest,'at':utcnow(),'source_BO3':2048,'policy_seed':20261124981,
            'opponents':[{**row,'BO3':256} for row in manifest['opponents']],
            'scope':'Fresh complete development BO3; fixed 128 per opponent-seat; no seed control for the native game RNG.'})
        protocol=STUDY/'DEVELOPMENT_PROTOCOL.json'
        atomic_json(protocol,{**{k:parent[k] for k in ('source_roster','card_metadata','response_model','repair_protocol','base_diagnostic_protocol')},
            'at':utcnow(),'authority':ref(auth),'inventory':ref(inventory),'historical_exclusions':ref(exclusions),
            'development_schedule':ref(schedule),'reference_guard':'avoid_ready_promotion','prior_causal_study':follow['archive'],
            'source_runtime':[ref(ROOT/f) for f in (SOURCE_WORKER,'scripts/hs4_attack_follow_validate_worker.py',
                'ptcg_lab/evaluate.py','.venv/Lib/site-packages/kaggle_environments/envs/cabt/cg/cg.dll')],
            'native':{'mechanics_worlds':8,'terminal_worlds':8,'mechanics_seed':20261124983,'terminal_seed':20261124984,
                'mechanics_actions':64,'terminal_step_limit':1536,'terminal_turn_limit':36},
            'root':'Only the fixed main-menu root where frozen A ends the turn and the already frozen highest printed-damage legal attack can reach opposing active HP. Both actions share an exact public root and sampled worlds, with original A memory clones through its following complete turn. Native confirmation is a separately scored outcome, never part of the policy input or intent-to-treat filter. Trace both deterministic opposing evaluators under equal quotas, then shared suffix.',
            'cohorts':{'initial_development_BO3':2048,'max_development_BO3':4096,'expansion_block':1024,
                'expansion_rule':'Expand by blocks only before any terminal scores are opened, if complete public trigger sources <120, coverage <6 opponents or <40 per seat, or all three newly defined public conditions change fewer than 55 roots. Keep all existing source BO3. If the forecast does not fit authorized compute and disk bounds, close the limited-coverage hypothesis as uncertain.',
                'fold_seed':20261124982,'folds':'128 complete BO3 per opponent-seat initially. Assign rounds by source slot within cell to four equal folds; folds 0 and 1 selection, folds 2 and 3 audit. All derived worlds inherit the source fold. Larger development follows the same deterministic folds. One fixed hash-selected public trigger root per complete source used for terminal comparisons; all opportunities retained for change-rate bounds.'},
            'public_rules':{'scope':'Up to these three fixed deterministic conditions. Read neither hand, deck, next draw, future opponent actions nor realized survival. Use public HP, exact typed energy matching with special colors, public attack costs, visible potential bench reprisal, visible replacements, printed recoil/energy discard flags, retreat costs, and remaining prizes. Nominal immediate game finish is a shared override, subject to native confirmation in mechanism labels.',
                'survive_ready':'Take when the original attacker can use a printed positive-damage attack with its visible typed energy after a conservative selected-attack cost penalty, and no opposing live bench has a printed lethal attack reachable with at most one typed attachment.',
                'replacement_ready':'Take when that same survival condition holds or a healthy own reserve has a positive-damage attack with currently attached energy and can replace the original if it is removed, or advance with the original active able to pay retreat without spending the replacement’s energy.',
                'continuity_race':'Take when the replacement-ready condition holds and the opponent cannot win immediately with the public prize value of our active if a live bench lethal is available. Preserve the common nominal finish override.'},
            'labels':'Use original A factual route to check next-own legal attack at entry, observed time of first legal menu, attacks actually made, responsible attacker identity, damage and prize deltas. On both native routes track root and next turn state, original survival, original-versus-replacement attacks, promotion, attachments, retreat, evolution, effective board damage/KO and prize events, terminating games and censoring. Unobserved reachable paths remain unknown. Truth and all future labels remain separate from public selectors.',
            'selection':{'minimum_on_selection':24,'minimum_on_check':24,'minimum_opponents':4,'minimum_per_seat':6,
                'min_terminal_coverage':.8,'min_mean_on_changed':.025,'both_responders_positive':True,
                'minimum_all_trigger_gain_vs_always':0.,'minimum_all_trigger_gain_vs_old_guard':0.,
                'procedure':'Estimate frozen candidates identically on selection folds. Pick at most one among all gates by its smaller of the two evaluator effects. Carry the same gates into disjoint audit folds. Reject if audit fails. Neither pooled outcomes nor a fitted alternative can rescue a failed candidate.'},
            'blind':{'practical_change_score':.025,'conservative_CI95_positive':True,'positive_both_responders':True,
                'test_vs_always_all_trigger_positive':True,'test_vs_old_on_all_trigger':True,'min_terminal_coverage':.80,
                'planning':'Estimate changed-source fraction and source-cluster variance in development. Require two-sided 95% half-width at most 2.5pp and target 80% power at preregistered practical positive effect. Convert conditional n to complete BO3 via the conservative observed change rate and stratify by all 16 opponent-seat cells. Round to equal cell blocks. Freeze quantity, budgets and literal chosen runtime before reading any blind result. Use 4,096 as calculation reference; an unpowered or unaffordable study closes as uncertainty without post-result expansion.'},
            'formal':{'whole_source_coupling_upper_bound':'For a deterministic public rule over frozen A with one changed decision channel, on common starts a full BO3 can differ only if original A would encounter a guard firing prior to first divergence. Use source-level any-change frequency and its 95% upper as the effect ceiling under that coupling. Also give the local game-score proxy as descriptive, not a BO3 conversion.',
                'min_weighted_improvement':.05,'positive_CI95_lower':True,'planning_start_per_arm':1640,
                'decision':'Proceed only after independent validation, reasonable possible/expected BO3 effect, prospective power and protected budget. Compare frozen original and a single fixed guard using the same 8 opponent weights and balanced seats.'},
            'analysis':{'bootstrap_seed':20261124985,'bootstrap':20000,'practical_damage':10,
                'minimum_good_calibration_source_BO3':50,'max_absolute_factual_prize_probability_bias':.15},
            'runtime':{'source_ceiling_seconds':18000,'pair_ceiling_seconds':9000,'source_workspace_forecast_bytes':5*2**30,
                       'physical_reserve_bytes':20*2**30}})
        used=s['budget_used']; path=AUTONOMY/'policy.json'; policy=read_json(path); budget=policy['budget']
        old={k:budget[k] for k in ('cpu_job_wall_hours_max','executed_research_experiments_max')}
        budget['cpu_job_wall_hours_max']=max(old['cpu_job_wall_hours_max'],
            round(used['cpu_job_wall_hours']+budget['cpu_job_wall_hours_reserved_final']+7.6,2))
        reserved=policy['stopping']['new_raw_research_runs_reserved_final']
        budget['executed_research_experiments_max']=max(old['executed_research_experiments_max'],
            used['executed_research_experiments']+reserved+2)
        allowance=STUDY/'DEVELOPMENT_BUDGET.json'
        atomic_json(allowance,{'at':utcnow(),'authority':ref(auth),'protocol':ref(protocol),'before':old,'after':{k:budget[k] for k in old},
            'basis':'Measured local 768 official BO3 source and downstream simulation. Prospective hard source and pair ceilings 5h and 2.5h; reserve additional bounded accounting/preparation. One serial 2-core native production and one serial 1-core scoring. No new GPU and no released final reserves.',
            'final_reserve':[8,12,reserved],'physical_reserve_bytes':20*2**30})
        atomic_json(path,policy)
        h['attackcontinuity']={'status':'source_admitted','runs':{},'goal':{'status':'active','created_unix':created,'thread_id':OWNER},
            'authority':ref(auth),'inventory':ref(inventory),'protocol':ref(protocol),'budget':ref(allowance),'baseline_budget_used':dict(used)}
        publish(s,'SOURCE_ADMITTED','Generate 2048 fixed development source BO3 using the accepted local official runner',start,
                [auth,inventory,exclusions,schedule,protocol,allowance])
        print(json.dumps({'inventory':ref(inventory),'protocol':ref(protocol),'source_BO3':2048,'archive_overlap':0,'budget':{k:budget[k] for k in old}}),flush=True)


def run_source():
    start=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='source_admitted' or 'source' in p['runs']:
            raise ValueError('Expected exactly one initial source allocation')
        cfg=read_json(verify(p['protocol'])); policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=s['budget_used']
        limit=cfg['runtime']['source_ceiling_seconds']; forecast=cfg['runtime']['source_workspace_forecast_bytes']
        if (used['executed_research_experiments']+1>cap['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
                or used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['new_workspace_artifacts_gib']+forecast/2**30>cap['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free<forecast+cfg['runtime']['physical_reserve_bytes']):
            raise ValueError('Initial source allocation violates protected resources')
        for item in cfg['source_runtime']:
            verify(item)
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs4-attackcontinuity-source_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); deadline=time.time()+limit
        params=run/'PARAMETERS.json'; atomic_json(params,{'protocol':p['protocol'],'deadline_unix':deadline})
        ident={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'job_kind':'HS4_attackcontinuity_local_sources',
               'compute_kind':'cpu','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(ident,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':ident,'protocol':p['protocol'],
            'deadline_unix':deadline,'source_worker':ref(ROOT/SOURCE_WORKER)})
        p.update(status='source_active'); p['runs']['source']=rid
        used['executed_research_experiments']+=1; s['research_stage']['regular_raw_runs']+=1
        s.update(active_run_id=rid,active_job=ident,current_phase='HS4_ATTACKCONTINUITY_SOURCE_ACTIVE',
                 next_action='Monitor the registered fixed development BO3 source generation')
        save(s); print(json.dumps(ident),flush=True)
        error=None; pid=None
        guard=KillOnCloseJob()
        try:
            with (run/'worker-stdout.log').open('wb') as out,(run/'worker-stderr.log').open('wb') as err:
                with subprocess.Popen([sys.executable,str(ROOT/SOURCE_WORKER),str(params)],cwd=ROOT,stdout=out,stderr=err) as child:
                    pid=child.pid
                    try:
                        guard.assign(pid)
                    except BaseException:
                        child.terminate(); raise
                    try:
                        code=child.wait(timeout=max(1,deadline-time.time()))
                        if code:
                            error=f'Local source process exited {code}'
                    except subprocess.TimeoutExpired:
                        guard.close(); child.wait(timeout=30); error='Source run reached the fixed deadline'
        except Exception as exc:
            error=str(exc)
        finally:
            guard.close()
        wall=time.monotonic()-start
        attempts=run/'attempts.json'; atomic_json(attempts,[{'attempt':1,'status':'failed' if error else 'complete',
            'worker_pid':pid,'counted_execution_seconds':wall,'GPU_seconds':0,'error':error}])
        if read_json(JOB_LOCK)!=ident:
            raise ValueError('Original tracked lease was replaced')
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in run.rglob('*') if f.is_file())/2**30
        p['source_attempt']=ref(attempts)
        if error:
            p.update(status='source_failed',failure=error)
        else:
            metrics=run/'metrics.json'; result=read_json(metrics)
            if result['source_BO3']!=2048 or result['protocol']!=p['protocol'] or not result['complete'] or result['paired_scores_read']:
                raise ValueError('New source evidence is incomplete')
            p.update(status='source_archived',source_metrics=ref(metrics))
        s.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(s,p['status'].upper(),'Check public trigger coverage before any outcome labels' if not error else 'Diagnose preserved originals',start,[])
        JOB_LOCK.unlink()
        if error:
            raise RuntimeError(error)
        print(json.dumps({'run':rid,'metrics':p['source_metrics']}),flush=True)


if __name__=='__main__':
    import os
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('mode',choices=('register','source'))
    parser.add_argument('--goal-created',type=int)
    opts=parser.parse_args()
    register(opts.goal_created) if opts.mode=='register' else run_source()
