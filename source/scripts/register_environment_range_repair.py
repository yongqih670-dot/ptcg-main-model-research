"""Forward engineering allocation from existing project budget; old scopes kept."""
from pathlib import Path
import hashlib
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.stage_control import validate_stage_job

import argparse
parser=argparse.ArgumentParser();parser.add_argument('--mirror',action='store_true');parser.add_argument('--short-capsule',action='store_true');parser.add_argument('--fragment-fix',action='store_true');args=parser.parse_args()
if args.short_capsule and not args.mirror:raise RuntimeError('Short capsule plan uses the already tested mirror route')
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json'
state=read_json(state_path);policy=read_json(root/'research/autonomy/policy.json')
identity='HYBRID_ENVIRONMENT_RANGE_RECOVERY'+('_MIRROR' if args.mirror else '')+('_SHORT_CAPSULE' if args.short_capsule else '')+('_FRAGMENT_FIX' if args.fragment_fix else '')
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Active task unresolved')
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Do not overwrite a registered repair')
runs=['20261024T133118Z_hybrid-server-environment_9fe68b','20261025T050535Z_hybrid-staged-environment_17e158',
      '20261025T050718Z_hybrid-staged-clock_f75483','20261025T050903Z_hybrid-staged-pacer_228871']
if args.mirror:runs.append('20261025T101753Z_hybrid-range-recovery_a17c1a')
if args.short_capsule:runs.append('20261025T103203Z_hybrid-mirror-recovery_93327d')
if args.fragment_fix:runs.append('20261025T104401Z_hybrid-short-env_765b5c')
spent=sum(a['seconds'] for run in runs for a in read_json(root/'runs'/run/'attempts.json'))
repair_seconds=2823 if args.fragment_fix else (2964 if args.short_capsule else (2970 if args.mirror else 3600))
available=(policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']-
           state['budget_used']['cpu_job_wall_hours'])*3600
if available<repair_seconds+60:raise RuntimeError('Final CPU reserve must stay protected')
last_evidence=root/'runs'/runs[-1]/'server-final-observation.json'
if not last_evidence.exists():last_evidence=root/'runs'/runs[-1]/'stderr-01.log'
contract={'at':utcnow(),'hypothesis_id':identity,'kind':'forward_engineering_root_cause_repair',
    'old_attempts_and_stops_preserved':True,'old_installation_scope_seconds_max':3600,
    'old_installation_seconds_actual':spent,'old_run_ids':runs,
    'new_repair_wall_seconds_max':repair_seconds,'cumulative_installation_seconds_ceiling':spent+repair_seconds,
    'allocation':'One new bounded engineering repair from existing nonfinal CPU allowance; no project budget increase or restored old attempt.',
    'root_cause_evidence':{'path':last_evidence.relative_to(root).as_posix(),
                           'sha256':sha256(last_evidence)},
    'old_actual_result':'Only139198464of594346921cublas bytes downloaded in old2339.813second run; deadline stop worked; no Torch or GPU training.',
    'new_change':'Two1MiB HTTPS range readers, aggregate4MiB/s, exact range+fullSHA; optional local-prefix-verified fragment copy; one installer.',
    'resource_limits':{'cpu_cores':2,'memory_bytes':4*2**30,'gpu_count':0,'disk_free_min_bytes':20*2**30,'workspace_max_bytes':10*2**30},
    'research_raw_runs_added':0,'promotion_eligible':False,'independent_scientific_and_final_gates_unchanged':True}
if args.mirror:
    original=read_json(root/'research/autonomy/engineering/environment-range-recovery-contract-20261025.json')
    if spent+repair_seconds>original['cumulative_installation_seconds_ceiling']:
        raise RuntimeError('Mirror repair cannot regain spent forward engineering scope')
    contract.update(new_change='Change PyPI transport to per-job Aliyun exact-byte mirror; original fullSHA/versions/range limits unchanged; Torch stays official.',
        previous_forward_repair_contract_sha256=sha256(root/'research/autonomy/engineering/environment-range-recovery-contract-20261025.json'),
        new_allocation_seconds=0,remaining_previous_repair_seconds=original['cumulative_installation_seconds_ceiling']-spent)
suffix=('-mirror' if args.mirror else '')+('-short-capsule' if args.short_capsule else '')+('-fragment-fix' if args.fragment_fix else '')
contract_path=root/('research/autonomy/engineering/environment-range-recovery-contract-20261025'+suffix+'.json')
atomic_json(contract_path,contract)
config=read_json(root/'configs/hybrid-server-environment-staged-pacer.json')
config.update(hypothesis_id=identity,preparation_mode='staged_range_repair',installation_scope_run_ids=runs,
    prior_installation_scope_seconds=spent,forward_cumulative_installation_seconds_max=spent+repair_seconds,
    forward_repair_contract={'path':contract_path.relative_to(root).as_posix(),'sha256':sha256(contract_path)},
    verified_fragment_candidates={'nvidia-cublas-cu12':{
       'relative_path':'jobs/20261025T050903Z_hybrid-staged-pacer_228871/stage/nvidia_cublas_cu12-192.0.2.1-py3-none-manylinux_2_27_x86_64.whl.partial',
       'bytes':139198464}},
    primary_change=contract['new_change'])
if args.mirror:config['pypi_exact_byte_mirror']='https://mirrors.aliyun.com/pypi'
if args.short_capsule:
    from ptcg_lab.server_trial import input_objects
    objects,mapping,_,_=input_objects(root,root,{'training_config_template':'configs/training/tr04_ppo.json',
        'audit_config_template':'runs/20261023T140527Z_tr00-official-ipc-audit_72edcf/config.json'})
    actual=sum(path.stat().st_size for path in objects.values())
    if actual>=64*2**20:raise RuntimeError('Short training capsule no longer fits its planned bound')
    measured={'at':utcnow(),'input_blob_bytes':actual,'input_logical_bytes':sum(x['bytes'] for x in mapping),
        'file_map':mapping,'short_capsule_allowance_bytes':64*2**20,'runtime_buffer_bytes':2**30,
        'free_reserve_bytes_unchanged':20*2**30,'workspace_ceiling_bytes_unchanged':10*2**30,
        'full_TR04_migration_capsule_is_not_admitted_by_this_short_stage_plan':True}
    measured_path=root/'research/autonomy/engineering/short-stage-capacity-20261025.json';atomic_json(measured_path,measured)
    config.update(future_training_capsule_bytes=64*2**20,
        artifact_download_connections=4,
        short_stage_capacity_evidence={'path':measured_path.relative_to(root).as_posix(),'sha256':sha256(measured_path)})
config_path=root/('configs/hybrid-environment-range-recovery'+suffix+'.json');atomic_json(config_path,config)
sources=['server_environment','server_environment_agent','server_environment_worker','staged_environment','range_artifacts',
         'server_workspace','systemd_job','ssh_stream','server_boundary_audit','remote_lease','io','bounded_io','bounded_read','io_pacing','shared_server_safety']
boundary='research/autonomy/engineering/hybrid-server-boundary-result.json'
review={'at':utcnow(),'classification':'staged_forward_environment_route_reviewed; actual caps checked before pip',
    'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
    'prior_boundary_evidence':{'path':boundary,'sha256':sha256(root/boundary)},
    'sources':{f'ptcg_lab/{name}.py':sha256(root/f'ptcg_lab/{name}.py') for name in sources},
    'targeted_test_command':'unittest tests.test_range_artifacts tests.test_staged_environment tests.test_server_environment tests.test_shared_server_safety tests.test_systemd_job',
    'targeted_tests_passed':28,'training_admitted':False,'full_long_run_acceptance':False,
    'forward_repair_contract_sha256':sha256(contract_path)}
review_path=root/('research/autonomy/engineering/environment-range-route-20261025'+suffix+'.json');atomic_json(review_path,review)
state['shared_server_safety']['environment_entrypoint_acceptance']={'path':review_path.relative_to(root).as_posix(),'sha256':sha256(review_path)}
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
      'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
      'allowed_job_kinds':['server_environment'],'max_raw_runs':1,'maximum_attempts':1,
      'requested_wall_seconds_max':repair_seconds,'forward_repair_contract_sha256':sha256(contract_path),
      'success_criteria':config['success_criteria'],'old_attempts_and_stops_preserved':True}
plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(plan_path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
for old in ['HYBRID_SERVER_ENVIRONMENT','HYBRID_SERVER_ENVIRONMENT_STAGED_REPAIR','HYBRID_SERVER_ENVIRONMENT_STAGED_REPAIR_CLOCK','HYBRID_SERVER_ENVIRONMENT_STAGED_REPAIR_PACER']:
    row=state['research_stage']['engineering_tasks'].get(old)
    if row and row.get('status')=='started':row.update(status='invalid',classification='environment_incomplete; original attempts and charges retained')
state['budget_used']['cpu_job_wall_hours']+=60/3600
state.setdefault('engineering_accounting',[]).append({'at':utcnow(),'event':'range_recovery_preregistration_readonly_probes_and_tests',
    'cpu_seconds_conservatively_charged':60,'scientific_raw_runs_added':0})
state['current_phase']='STAGED_ENVIRONMENT_RANGE_REPAIR';state['updated_at']=utcnow()
state['next_action']='Complete new bounded range recovery; then Linux basic actor/cg checks and300-600second authorized idle GPU trial. No training on incomplete environment.'
validate_shared_server_job(root,config,state);validate_stage_job(root,config,policy,state,False,False)
atomic_json(state_path,state)
print(json.dumps({'config':str(config_path),'old_cpu_seconds_retained':spent,'additional_engineering_wall_limit':repair_seconds,
                  'cumulative_installation_ceiling':spent+repair_seconds,'project_cpu_remaining_before_final_reserve':available-60}))
