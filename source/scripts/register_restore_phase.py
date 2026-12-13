"""Declare lossless packaging, then a bounded CPU-only Linux TR04 restore."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


parser=argparse.ArgumentParser();parser.add_argument('--capsule-run');parser.add_argument('--connect-repair',action='store_true');args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job first')
validate_no_unreconciled_remote(root,state)
remote=bool(args.capsule_run);identity='TR04_LINUX_COMPACT_RESTORE' if remote else 'TR04_LOSSLESS_RESTORE_CAPSULE'
if args.connect_repair:
    if not remote:raise ValueError('Connect repair is only for server restore')
    identity+='_CONNECT_RECOVERY'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Restore phase already registered; recover existing run')
def evidence(path):return {'path':path,'sha256':sha256(root/path)}
if not remote:
    config={'job_kind':'compact_audit','audit_variant':'lossless_restore_capsule','hypothesis_id':identity,
        'project_path':str(root),'origin_run_id':'20261023T182702Z_tr04-ppo-lambda99_f9bdaf',
        'origin_checkpoint_sha256':'34f2a4db2602ccf041ba274c44c286af689aff362bfb79780709af1acddef1f4',
        'history_pack_run_id':'20261025T125117Z_tr04-lossless-history_641fe8',
        'history_manifest_sha256':'b2652e03c62548ec464a69834ad973b48744416b3b530505045463eacd5f68f7',
        'prefix_path':'runs/20261024T112017Z_hybrid-compact-restore_451ff1/archive-prefix.json',
        'prefix_sha256':'3bc8bc91d607bd2bd4bf729c36132e91e29497b088fc1e506eb3411adf7d7755',
        'workers':1,'maximum_attempts':1,'engineering_only':True,'model_selection_forbidden':True,
        'success_criteria':'All complete original31 history members plus checkpoint/prefix/35pending shards/35summaries reconstruct exact original SHA; update input fingerprints frozen; raw originals preserved'}
    wall=300
else:
    directory=(root/'runs'/args.capsule_run).resolve()
    if directory.parent!=root/'runs':raise ValueError('Restore capsule run escaped workspace')
    packed=read_json(directory/'metrics.json')
    if not packed.get('complete') or packed.get('full_history_members')!=31 or packed.get('tail_shards')!=35:raise ValueError('Actual complete lossless capsule evidence missing')
    original=read_json(root/'runs/20261025T114247Z_server-basic-profile_afc365/config.json')
    fields=['project_path','project_id','host','port','user','identity_file','training_config_template','training_config_template_sha256',
        'audit_config_template','audit_config_template_sha256','protected_actor_source_manifest_path','protected_actor_source_manifest_sha256']
    config={key:original[key] for key in fields}
    config.update(job_kind='remote_training_check',check_variant='compact_restore',hypothesis_id=identity,
        workers=1,maximum_attempts=1,engineering_only=True,model_selection_forbidden=True,
        compact_restore_wall_seconds=3600,full_long_unattended_acceptance=False,
        restore_capsule_path=(directory/'restore-capsule.json').relative_to(root).as_posix(),
        restore_capsule_sha256=sha256(directory/'restore-capsule.json'),
        input_capsule_run_id='20261025T112415Z_server-basic-emptyfix_b4d517',
        input_capsule_manifest_sha256=sha256(root/'runs/20261025T112415Z_server-basic-emptyfix_b4d517/remote-training-manifest.json'),
        success_criteria='Real resource-capped Linux CPU restore of127model/97optimizer/allRNG bytes/31history/35tail5430decisions; exact cursor/stats/GAE/logp inputs;48conditional logp within original1e-4; two published recovery points and fresh-process rejection of uncommitted hot checkpoint. CUDA application/live ACK/long training remain closed')
    wall=3600
    if args.connect_repair:
        parents=['20261025T131110Z_tr04-linux-restore_f1f739']
        spent=sum(a['seconds'] for name in parents for a in read_json(root/'runs'/name/'attempts.json'))
        proof=read_json(root/'research/autonomy/engineering/restore-connect-reprobe-20261025.json')
        actual=json.loads(proof['stdout'])
        if proof['returncode']!=0 or actual['failed_run_directory_exists'] or 'LoadState=not-found' not in actual['failed_unit_properties']:
            raise RuntimeError('Failed connect job absence not verified')
        config.update(compact_restore_repair_parent_run_ids=parents,prior_compact_restore_seconds=spent)
        wall=int(3600-spent)
        state['research_stage']['engineering_tasks']['TR04_LINUX_COMPACT_RESTORE'].update(status='invalid',
            reason='SSH TCP connect timeout before endpoint bootstrap; read-only reprobe verified absent run directory and unit. Preserve12.39s and original3600s total scope.')
    sources={path.relative_to(root).as_posix():sha256(path) for path in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in path.parts}
    sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
    sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
    review={'at':utcnow(),'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
        'actual_environment_evidence':evidence('runs/20261025T104930Z_hybrid-fragment-fix_f4b600/metrics.json'),
        'actual_short_trial_evidence':evidence('runs/20261025T115020Z_server-gpu-short_932332/metrics.json'),
        'actual_restore_capsule_evidence':evidence((directory/'metrics.json').relative_to(root).as_posix()),
        'sources':sources,'role':'compact_cpu_restore_only','long_unattended_training_admitted':False,
        'targeted_tests_passed':31,'test_command':'unittest tests.test_restore_capsule tests.test_server_trial tests.test_shared_server_safety tests.test_history_delta tests.test_training_checkpoint tests.test_systemd_job',
        'resource_profile':{'cpu_cores':2,'memory_bytes':4*2**30,'gpu_visible':False,'own_io_mib_s':4,'full_expansion_forecast_required':True},
        'TR04_original_training_attempt_untouched':True,'numerical_logp_tolerance_predeclared':1e-4}
    if args.connect_repair:review['prior_route_review_preserved']=state['shared_server_safety']['compact_restore_entrypoint_review']
    review_path='research/autonomy/engineering/tr04-linux-compact-route-20261025'+('-connect-repair' if args.connect_repair else '')+'.json';atomic_json(root/review_path,review)
    state['shared_server_safety']['compact_restore_entrypoint_review']=evidence(review_path)
config_path=root/'configs'/('tr04-server-compact-restore-connect-repair.json' if args.connect_repair else 'tr04-server-compact-restore.json' if remote else 'tr04-lossless-restore-capsule.json');atomic_json(config_path,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'allowed_job_kinds':[config['job_kind']],'requested_wall_seconds_max':wall,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'scientific_strength_evidence':False,'model_selection_forbidden':True,'TR04_attempt_or_budget_reset':False,
    'old_research_counts_and_stops_preserved':True,'success_criteria':config['success_criteria']}
plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(plan_path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(root,config,state)
state['updated_at']=utcnow();state['current_phase']='TR04_LINUX_COMPACT_RESTORE_REGISTERED' if remote else 'TR04_RESTORE_CAPSULE_REGISTERED'
state['next_action']='Collect same bounded CPU compact restore and terminal receipt first; preserve all artifacts and original TR04 time/attempt; CUDA application and live ACK remain pending.' if remote else 'Run registered controlled local restore capsule preparation; then register Linux CPU compact restore against actual capsule evidence.'
atomic_json(state_path,state)
print({'config':str(config_path),'wall_seconds_max':wall,'remote_CPU_only':remote,'research_run_count_unchanged':state['budget_used']['executed_research_experiments']})
