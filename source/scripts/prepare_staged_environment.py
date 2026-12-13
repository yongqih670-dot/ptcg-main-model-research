"""Record the user-authorized staged installer route without resetting research."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.staged_environment import recovery_descriptor

root = Path(__file__).resolve().parents[1]
import argparse
parser=argparse.ArgumentParser();parser.add_argument('--revision',choices=['clock','pacer'],default=None)
revision=parser.parse_args().revision
state_path = root/'research/autonomy/state.json'
state = read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():
    raise RuntimeError('Resolve active job before route registration')
parent = '20261024T133118Z_hybrid-server-environment_9fe68b'
config = read_json(root/'runs'/parent/'config.json')
scope_runs=[parent]
if revision in ('clock','pacer'):scope_runs.append('20261025T050535Z_hybrid-staged-environment_17e158')
if revision=='pacer':scope_runs.append('20261025T050718Z_hybrid-staged-clock_f75483')
spent = sum(x['seconds'] for run_id in scope_runs for x in read_json(root/'runs'/run_id/'attempts.json'))
config.update(preparation_mode='staged_direct_recovery',
    hypothesis_id='HYBRID_SERVER_ENVIRONMENT_STAGED_REPAIR'+('_'+revision.upper() if revision else ''), recovery_parent_run_id=parent,
    installation_scope_run_ids=scope_runs,
    recovery_parent_manifest_sha256=sha256(root/'runs'/parent/'remote-wheel-manifest.json'),
    prior_installation_scope_seconds=spent,
    primary_change='Reuse exact archived 18-wheel prefix; download remaining pinned official wheels directly, sequentially, within original installation scope; CPU-only setup.',
    success_criteria='44 pinned installed versions; verified prefix files; actual CPU2/RAM4GiB/swap0 and owned paths before pip; 10GiB workset/20GiB reserve; official cg and Torch CPU smoke; durable receipts and same service terminal identity.')
manifest = read_json(root/config['wheelhouse_manifest_path'])
items = sorted(manifest['files'], key=lambda x:(x['name'].lower()!='pip',x['name'].lower()=='torch',x['name'].lower()))
proof = recovery_descriptor(root,config,items)
import json
proof_bytes = len(json.dumps(proof).encode())
if proof_bytes>450000:raise RuntimeError('Prefix proof exceeds bounded control request')
source_names = ['server_environment','server_environment_agent','server_environment_worker','staged_environment',
                'server_workspace','systemd_job','ssh_stream','server_boundary_audit','remote_lease',
                'io','bounded_io','bounded_read','io_pacing','shared_server_safety']
boundary = 'research/autonomy/engineering/hybrid-server-boundary-result.json'
review = {'at':utcnow(),'classification':'staged_installation_route_reviewed_not_long_run_acceptance',
          'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
          'prior_boundary_evidence':{'path':boundary,'sha256':sha256(root/boundary)},
          'sources':{f'ptcg_lab/{name}.py':sha256(root/f'ptcg_lab/{name}.py') for name in source_names},
          'targeted_tests':{'command':'unittest tests.test_staged_environment tests.test_server_environment tests.test_shared_server_safety tests.test_systemd_job tests.test_supervisor'+(' tests.test_bounded_read' if revision=='pacer' else ''),'passed':36 if revision=='pacer' else (31 if revision=='clock' else 30)},
          'kernel_caps_must_be_rechecked_in_actual_service_before_first_install':True,
          'full_long_unattended_acceptance':False,'training_admitted':False,
          'prefix_proof_bytes':proof_bytes,'original_scope_seconds_max':3600,'prior_scope_seconds':spent,
          'new_attempt_wall_seconds_max':2400,'remaining_original_scope_seconds':3600-spent}
review_path = root/('research/autonomy/engineering/staged-environment-route-20261025'+('-'+revision if revision else '')+'.json')
atomic_json(review_path,review)
state['shared_server_safety']['environment_entrypoint_acceptance']={
    'path':review_path.relative_to(root).as_posix(),'sha256':sha256(review_path)}
state['shared_server_safety']['installation_route_admitted']=True
state['shared_server_safety']['new_server_install_or_training_admitted']=False
state['shared_server_safety']['scope_note']='Staged CPU-only environment route admitted; GPU trial still requires basic correctness and an authorized idle GPU. Long unattended acceptance pending.'
state['current_phase']='STAGED_ENVIRONMENT_FIRST'
state['updated_at']=utcnow()
event={'at':utcnow(),'event':'staged_installer_route_registration','cpu_seconds_conservatively_charged':45,
       'reason':'Bounded local staging tests/read-only probes and preceding uncharged focused checks; no training or research run.'}
if not any(x.get('event')==event['event'] for x in state.get('engineering_accounting',[])):
    state['budget_used']['cpu_job_wall_hours']+=45/3600
    state.setdefault('engineering_accounting',[]).append(event)
validate_shared_server_job(root,config,state)
config_path=root/('configs/hybrid-server-environment-staged'+('-'+revision if revision else '')+'.json')
atomic_json(config_path,config)
import hashlib
identity=config['hypothesis_id']
plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json'
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
      'parent_task_id':'HYBRID_SERVER_ENVIRONMENT','parent_run_id':parent,
      'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
      'allowed_job_kinds':['server_environment'],'max_raw_runs':1,'maximum_attempts':1,
      'original_installation_scope_seconds_max':3600,'prior_installation_scope_seconds':spent,
      'requested_wall_seconds_max':2400,'success_criteria':config['success_criteria'],
      'no_research_promotion_claim':True}
if identity in state['research_stage']['engineering_tasks']:
    raise RuntimeError('Staged task already registered; use its immutable contract')
atomic_json(plan_path,plan)
state['research_stage']['engineering_tasks'][identity]={
    'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
from ptcg_lab.stage_control import validate_stage_job
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
atomic_json(state_path,state)
print(json.dumps({'config':str(config_path),'proof_bytes':proof_bytes,'remaining_scope_seconds':3600-spent,'review':str(review_path)}))
