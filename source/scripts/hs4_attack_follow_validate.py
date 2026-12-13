"""Preregister and run an independent whole-BO3 attack follow-up."""
import argparse
import gzip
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
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_attack_follow_control import FOLLOW,load,publish
from scripts.hs4_attack_follow_report import read_rows
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK

WORKER='scripts/hs4_attack_follow_validate_worker.py'


def register():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='development_archived':
            raise ValueError('Only complete development outcomes may freeze the new validation')
        dev=read_json(verify(phase['development'])); cfg=read_json(verify(phase['protocol']))
        if dev['original_parity_fraction']<.95:
            raise ValueError('Development episode reproduction coverage is insufficient to move to the validation phase')
        keys=set(read_json(verify(cfg['previous_exclusions']))['keys'])
        old=read_rows(cfg['previous_census'])
        if len(old)!=1024 or any(row['duplicate'] for row in old):
            raise ValueError('Most recent opened source cohort differs')
        for row in old:
            keys.update((row['source_SHA256'],row['public_trajectory_SHA256']))
        engineering_ref=ref(FOLLOW/'LOCAL_ENGINEERING_RECEIPT.json'); engineering=read_json(verify(engineering_ref))
        if not engineering['fixture_only'] or engineering['source_BO3']!=2 or {r['seat'] for r in engineering['rows']}!={0,1}:
            raise ValueError('Local source-engineering fixture does not cover two observed complete seats')
        for binding in engineering['replays']:
            with gzip.open(verify(binding),'rt',encoding='utf-8') as stream:
                episode=json.load(stream)
            aligned,_=extract_aligned(episode,binding['sha256'],native_archive=True)
            keys.update((binding['sha256'],trajectory_sha(aligned)))
        exclusion=FOLLOW/'INDEPENDENT_EXCLUSIONS.json'
        atomic_json(exclusion,{'at':utcnow(),'previous_attack_census':cfg['previous_census'],
            'previous_exclusions':cfg['previous_exclusions'],'engine_fixture':engineering_ref,'keys':sorted(keys),
            'disjoint_at_complete_BO3':True})
        original=read_json(verify(cfg['fresh_schedule']))
        schedule=FOLLOW/'INDEPENDENT_SCHEDULE.json'; contract=FOLLOW/'INDEPENDENT_PREREGISTRATION.json'
        n=768
        atomic_json(schedule,{**original,'source_BO3':n,'policy_seed':20261124961,'at':utcnow(),
            'opponents':[{**row,'BO3':96} for row in original['opponents']],
            'scope':'Untouched complete official CABT Windows sources; fresh env RNG; fixed 48 BO3 per opposing policy and seat.'})
        roster=read_json(verify(cfg['source_roster']))
        chosen=dev['one_public_condition_selected']; confirm=chosen or 'avoid_ready_promotion'
        runtime=[ref(ROOT/f) for f in (WORKER,'scripts/hs4_attack_follow_independent_report.py',
            'scripts/hs4_attack_follow_worker.py','scripts/hs4_attack_follow_report.py','scripts/hs4_attack_worker.py',
            'ptcg_lab/evaluate.py','ptcg_lab/hs4_attack_follow.py','ptcg_lab/hs4_attack_damage.py',
            '.venv/Lib/site-packages/kaggle_environments/envs/cabt/cg/cg.dll')]
        runtime.append(roster['windows_native'])
        atomic_json(contract,{**{k:cfg[k] for k in ('card_metadata','response_model','source_roster','repair_protocol','base_diagnostic_protocol')},
            'at':utcnow(),'development':phase['development'],'development_protocol':phase['protocol'],
            'authority':phase['authority'],'fresh_schedule':ref(schedule),'exclusion_index':ref(exclusion),
            'runtime_bindings':runtime,'free_reserve_bytes':20*2**30,'ceiling_seconds':14400,
            'native':{**cfg['native'],'terminal_seed':20261124963},'analysis':{**cfg['analysis'],'seed':20261124964,'bootstrap':20000},
            'validation':{'sources':n,'max_roots':128,'root_seed':20261124962,'per_opponent_seat':48,
                'guard':confirm,'development_admitted_guard':chosen,
                'planned_volume_basis':'68/1024 triggers in previous study. 768 distinct BO3 give roughly 51 before any public condition. At most one fixed uniform hashed shared decision per available complete source. No outcome-adaptive expansion.',
                'primary_estimand':'Target opponent-seat weights times empirical trigger fractions; within trigger strata separately evaluate changed roots and all opportunities. Same initial hidden samples and RNG for A vs alternate, separate from development. At the following own turn both arms use cloned frozen A in the two primary variants. Root decisions only use the public guard.',
                'promotion_decision':'No guarded change unless admitted on development and independent data: minimum 20 changed sources, >=4 opponents and >=5 sources at each seat, 80% native and terminal coverage, +2.5pp guard-selected paired score vs A, strictly positive censoring-inclusive clustered lower endpoint, positive under both fixed responders and positive all-opportunity point vs always attack. No official matches otherwise.',
                'fallback':'When development admitted none, evaluate the same one named readiness condition descriptively and replicate the causal contrasts. An unfavorable or unsupported condition does not create a replacement.',
                'min_changed':20,'min_opp':4,'min_seat':5,'min_coverage':.8,'min_gain':.025},
            'formal_if_passed':{'series_per_arm':1640,'seats_balanced':True,'min_weighted_gain':.05,
                'strict_positive_CI95_lower':True,'arms':['frozen A','same frozen A + exactly one public guard']}})
        used=state['budget_used']; path=AUTONOMY/'policy.json'; policy=read_json(path); budget=policy['budget']
        used['cpu_job_wall_hours']+=engineering['CPU_seconds']/3600
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in (FOLLOW/'LOCAL_ENGINEERING_BO3').rglob('*')
                                              if f.is_file())/2**30
        before={k:budget[k] for k in ('cpu_job_wall_hours_max','executed_research_experiments_max')}
        budget['cpu_job_wall_hours_max']=max(before['cpu_job_wall_hours_max'],
            round(used['cpu_job_wall_hours']+budget['cpu_job_wall_hours_reserved_final']+4.1,2))
        reserve=policy['stopping']['new_raw_research_runs_reserved_final']
        budget['executed_research_experiments_max']=max(before['executed_research_experiments_max'],
            used['executed_research_experiments']+reserve+1)
        allowance=FOLLOW/'INDEPENDENT_LOCAL_BUDGET.json'
        atomic_json(allowance,{'at':utcnow(),'protocol':ref(contract),'before':before,'after':{k:budget[k] for k in before},
            'ordinary_raws_added':1,'protected_final_raws':reserve,
            'CPU_cores':2,'GPU_seconds':0,'current_physical_free':shutil.disk_usage(ROOT).free,
            'reason':'Single bounded local job holds complete replay evidence, uses the same official runner, and removes slow return transport. 768 fixed BO3 and subsequent one-core causal scoring; protected project reserves retained.'})
        atomic_json(path,policy)
        phase.update(status='independent_admitted',independent_protocol=ref(contract),independent_budget=ref(allowance),
                     local_engineering_fixture=engineering_ref)
        publish(state,'INDEPENDENT_ADMITTED','Generate the sealed genuinely fresh independent local BO3 cohort',began,
                [exclusion,schedule,contract,allowance])
        print(json.dumps({'protocol':phase['independent_protocol'],'guard':confirm,'development_admitted':chosen,'planned_sources':n}),flush=True)


def run():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='independent_admitted':
            raise ValueError('No fixed independent ticket is available')
        cfg=read_json(verify(p['independent_protocol'])); budget=read_json(AUTONOMY/'policy.json')['budget']; usage=s['budget_used']
        limit=cfg['ceiling_seconds']; forecast=3072*2**20
        if (usage['executed_research_experiments']+1>budget['executed_research_experiments_max']-6
                or usage['cpu_job_wall_hours']+limit/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']
                or usage['new_workspace_artifacts_gib']+forecast/2**30>budget['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free<forecast+cfg['free_reserve_bytes']):
            raise ValueError('Independent schedule exceeds protected local capacity')
        for item in cfg['runtime_bindings']:
            verify(item)
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs4-attackfollow-independent_'+uuid4().hex[:6]
        root=ROOT/'runs'/rid; root.mkdir(); deadline=time.time()+limit
        params=root/'PARAMETERS.json'; atomic_json(params,{'protocol':p['independent_protocol'],'deadline_unix':deadline})
        identity={'run_id':rid,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),
            'job_kind':'HS4_attackfollow_independent_local','compute_kind':'cpu','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        atomic_json(root/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'protocol':p['independent_protocol'],
                    'worker':ref(ROOT/WORKER),'deadline_unix':deadline})
        p.update(status='independent_active'); p['runs']['independent']=rid
        usage['executed_research_experiments']+=1; s['research_stage']['regular_raw_runs']+=1
        s.update(active_run_id=rid,active_job=identity,current_phase='HS4_ATTACKFOLLOW_INDEPENDENT_ACTIVE',
                 next_action='Observe the hard-limited independent native run')
        save(s); print(json.dumps(identity),flush=True)
        pid=None; return_code=None; problem=None
        guard=KillOnCloseJob()
        try:
            with (root/'worker-stdout.log').open('wb') as out,(root/'worker-stderr.log').open('wb') as err:
                with subprocess.Popen([sys.executable,str(ROOT/WORKER),str(params)],cwd=ROOT,stdout=out,stderr=err) as child:
                    pid=child.pid
                    try:
                        guard.assign(pid)
                    except BaseException:
                        child.terminate(); raise
                    try:
                        return_code=child.wait(timeout=max(1,deadline-time.time()))
                    except subprocess.TimeoutExpired:
                        guard.close(); child.wait(timeout=30); problem='bounded_local_deadline_reached'
        except Exception as error:
            problem=str(error)
        finally:
            guard.close()
        if not problem and return_code:
            problem=f'Local worker exited with status {return_code}'
        attempts=root/'attempts.json'
        atomic_json(attempts,[{'attempt':1,'result':'failed' if problem else 'completed','worker_pid':pid,
            'counted_execution_seconds':time.monotonic()-began,'GPU_seconds':0,'error':problem}])
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('The sole controller job identity changed')
        usage['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in root.rglob('*') if f.is_file())/2**30
        p['independent_attempt']=ref(attempts)
        if problem:
            p.update(status='independent_failed',independent_failure=problem)
        else:
            output=root/'metrics.json'; m=read_json(output)
            if not m['complete'] or m['protocol']!=p['independent_protocol'] or m['source_BO3']!=cfg['validation']['sources']:
                raise ValueError('The independent source closure is incomplete')
            p.update(status='independent_archived',independent_metrics=ref(output))
        s.update(active_run_id=None,active_job=None,last_run_id=rid)
        publish(s,p['status'].upper(),'Diagnose original preserved artifacts' if problem else 'Open the one fixed independent analysis',began,[])
        JOB_LOCK.unlink()
        if problem:
            raise RuntimeError(problem)
        print(json.dumps({'run':rid,'metrics':p['independent_metrics']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('mode',choices=('register','run'))
    register() if parser.parse_args().mode=='register' else run()
