"""Admit and dispatch only the same-platform causal replay."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time
from uuid import uuid4

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

from pb2_hdd4_artifact_job import execute
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.hs4_attack_follow_control import FOLLOW,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK

WORKER='scripts/hs4_attack_follow_linux_worker.py'
CASE='HS4_attackfollow_development'


def register():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='routes_admitted':
            raise ValueError('Expected the prospective Linux promotion factorial')
        initial=read_json(verify(p['protocol']))
        mismatch=ref(FOLLOW/'WINDOWS_ORIGINAL_BANK_PARITY.json'); cross=read_json(verify(mismatch))
        if not (cross['masses']['old_responder']['A']['terminal_score']<8 or cross['masses']['rule_responder']['alternative']['terminal_score']<8):
            raise ValueError('No observed cross-engine terminal reproducibility boundary')
        prior=s['forward_phases']['HS4']['attack']
        old_run=ROOT/'runs'/prior['runs']['holdout']; old=read_json(old_run/'HS4_ATTACK_STORAGE.json')
        policy_path=AUTONOMY/'policy.json'; policy=read_json(policy_path); budget=policy['budget']; used=s['budget_used']
        limit=4200
        if used['cpu_job_wall_hours']+limit/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']:
            raise ValueError('Linux native route does not fit ordinary CPU headroom')
        protocol=FOLLOW/'LINUX_ROUTE_PROTOCOL.json'
        runtime=[ref(ROOT/f) for f in (WORKER,'scripts/hs4_attack_follow_worker.py','scripts/hs4_attack_follow_report.py',
            'ptcg_lab/hs4_attack_follow.py','ptcg_lab/hs4_attack_damage.py','scripts/pb2_hdd4_artifact_job.py')]
        atomic_json(protocol,{**initial,'diagnostic_protocol':p['protocol'],'same_platform_reason':mismatch,
            'previous_launcher_bytes':ref(FOLLOW/'before-linux-adapter/ORIGINAL_RUNTIME.json'),
            'runtime_bindings':runtime,'runtime':{**initial['runtime'],'linux_ticket_seconds':limit,'return_seconds':900},
            'development_public_rules':['finish_prizes','avoid_ready_promotion','guard_prize_race'],
            'selection':'At most one. Require fixed public coverage, conditional development difference >=+2.5pp in the equal old/rule following-A pair, and positive under both. Choose maximized worse-judge effect. Fallback is a descriptive fresh mechanism confirmation.'})
        cap=budget['executed_research_experiments_max']; reserve=policy['stopping']['new_raw_research_runs_reserved_final']
        budget['executed_research_experiments_max']=max(cap,used['executed_research_experiments']+reserve+1)
        amendment=FOLLOW/'LINUX_ROUTE_BUDGET.json'
        atomic_json(amendment,{'at':utcnow(),'authority':p['authority'],'protocol':ref(protocol),'raw_before':cap,
            'raw_after':budget['executed_research_experiments_max'],'final_raw_reserve':reserve,
            'reason':'One same-platform native replay of the 68-source fixed factorial after a concrete Windows terminal mismatch. Reuse existing resident archive. Physical reserve and established owned scratch budget preserved.',
            'previous_owned_profile':ref(old_run/'HS4_ATTACK_STORAGE.json')})
        if old['root']!=ACTIVE or old['free_reserve_bytes']!=20*2**30:
            raise ValueError('Prior measured owned profile differs')
        atomic_json(policy_path,policy)
        p.update(status='linux_admitted',initial_protocol=p['protocol'],protocol=ref(protocol),budget=ref(amendment),
                 windows_fixture=mismatch,linux_cache_run=old_run.name)
        publish(s,'LINUX_ADMITTED','Replay the original seed banks on the same platform before estimating factorial differences',began,[protocol,amendment])
        print(json.dumps({'protocol':p['protocol'],'limit':limit,'raw_cap':budget['executed_research_experiments_max']}),flush=True)


def dispatch():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='linux_admitted':
            raise ValueError('No active authority for one native development run')
        cfg=read_json(verify(p['protocol'])); roster=read_json(verify(cfg['source_roster']))
        for binding in cfg['runtime_bindings']:
            verify(binding)
        old_run=ROOT/'runs'/p['linux_cache_run']; amendment=read_json(verify(p['budget']))
        policy=read_json(AUTONOMY/'policy.json'); budget=policy['budget']; used=s['budget_used']
        growth=384*2**20; limit=cfg['runtime']['linux_ticket_seconds']
        if (used['executed_research_experiments']+1>budget['executed_research_experiments_max']-amendment['final_raw_reserve']
                or used['cpu_job_wall_hours']+limit/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']
                or used['new_workspace_artifacts_gib']+growth/2**30>budget['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free<budget['disk_free_gib_min']*2**30+growth):
            raise ValueError('Protected reserves prohibit native route admission')
        profile=read_json(verify(amendment['previous_owned_profile']))
        profile.update(allowed_cases=[CASE],authority=p['authority'],
            authority_canonical_sha256=sha256(json.dumps(p['authority'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            scope='Same owned measured CPU project capacity for attack follow-up only')
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs4-attackfollow-development_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); out=(FOLLOW/rid).relative_to(ROOT).as_posix()
        profile_path=run/'HS4_ATTACKFOLLOW_STORAGE.json'; atomic_json(profile_path,profile)
        files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py')}
        scripts=(WORKER,'scripts/hs4_attack_follow_worker.py','scripts/hs4_attack_worker.py','scripts/hs4_boss_worker.py',
            'scripts/hs4_pressure_probe.py','scripts/hs4_diagnostic.py','scripts/hs4_diagnostic_worker.py',
            'scripts/hs4_response_fit.py','scripts/hs4_register.py','scripts/hs4_report.py')
        files.update({name:ROOT/name for name in scripts})
        bindings=[p['protocol'],p['authority'],*(cfg[k] for k in ('source_roster','panel','original_pairs','fresh_schedule',
            'card_metadata','response_model','repair_protocol','base_diagnostic_protocol')),
            *(roster[k] for k in ('linux_native','HS3_search_schedule','HS2_predictor'))]
        bindings.extend({'path':roster['A']['path']+'/'+name,'sha256':digest} for name,digest in roster['A']['files'].items())
        files.update({x['path']:verify(x) for x in bindings})
        prior=read_json(old_run/'SOURCE_INPUTS.json')
        cache=[{'run_id':old_run.name,'file_map':[x for x in prior['files'] if x['path'] in files]}]
        deadline=time.time()+limit; os.environ['PTCG_PB2_DEADLINE']=str(deadline)
        params={'case':CASE,'forward_phase':'HS4','compute_kind':'cpu','CPU_cores':1,'project_root':ACTIVE,'project_id':PROJECT,
            'job_seconds_max':limit,'work_deadline_unix':deadline-1000,'download_seconds_max':cfg['runtime']['return_seconds'],
            'poll_seconds':30,'reserved_future_bytes':growth,'total_staging_growth_bytes':growth,
            'artifact_bytes_max':128*2**20,'output':out,'hs1_storage_profile':profile,
            'response_protocol':p['protocol'],'archive_references':[cfg['source_archive']]}
        ident={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':limit,'job_kind':CASE}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(ident,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':ident,'deadline_unix':deadline,
            'authority':p['authority'],'protocol':p['protocol'],'output':out,'source_worker':ref(ROOT/WORKER)})
        p.update(status='linux_active',diagnostic_storage_profile=ref(profile_path)); p['runs']['development']=rid
        used['executed_research_experiments']+=1; s['research_stage']['regular_raw_runs']+=1
        s.update(active_job=ident,active_run_id=rid,current_phase='HS4_ATTACKFOLLOW_LINUX_ACTIVE',
                 next_action='Observe authentic native route and original parity progress')
        save(s); print(json.dumps(ident),flush=True)
        try:
            metrics=execute(ROOT,run,read_json(ROOT/'configs/ac1-native-ppo-003.json'),params,files,WORKER,[out],cache)
        except Exception as error:
            atomic_json(run/'CONTROL_ERROR.json',{'at':utcnow(),'error':str(error),'must_reconcile_verified_terminal':True}); raise
        if metrics['source_count']!=68 or metrics['new_holdout_reads'] or read_json(JOB_LOCK)!=ident:
            raise ValueError('Causal route whole-source proof differs')
        path=run/'attempts.json'; atomic_json(path,[{'attempt':1,'result':'completed','counted_execution_seconds':time.monotonic()-began,'GPU_seconds':0}])
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for d in (run,ROOT/out) for f in d.rglob('*') if f.is_file())/2**30
        p.update(status='routes_archived',routes=ref(run/'metrics.json'),development_attempt=ref(path))
        s.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(s,'ROUTES_ARCHIVED','Run whole-source causal contrasts before new validation',began,[])
        JOB_LOCK.unlink()
        print(json.dumps({'run':rid,'routes':p['routes'],'parity':metrics['original_diagonal_parity']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('mode',choices=('register','run'))
    register() if parser.parse_args().mode=='register' else dispatch()
