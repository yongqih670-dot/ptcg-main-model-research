"""Sole-controller registration of one finite, isolated replay case."""
from pathlib import Path
import argparse,copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
p=argparse.ArgumentParser();p.add_argument('--case',choices=['baseline4','candidate4'],required=True);p.add_argument('--repeat',type=int,choices=[0,1],required=True)
p.add_argument('--reuse-inputs-from');p.add_argument('--repair-id');args=p.parse_args();identity=f'{args.case}-{args.repeat}'
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_job'] is None and state['active_run_id'] is None
assert state['status']=='stopped_by_user' and state['forward_phases']['TR12']['no_further_training']
assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
assert not state.get('current_user_pause') and not (ROOT/'research/autonomy/STOP').exists() and not (ROOT/'research/autonomy/job.lock').exists()
accept=read_json(OUT/'CPU-acceptance.json');assert accept['full_state_exact'] and accept['actual_exit_code']==0
tests=read_json(OUT/'performance-route-tests.json');assert tests['targeted_tests_passed']>=12 and tests['exact_packet_import_passed']
assert tests['optimizer_loop_AST_identical'] and tests['margin_bytes']>0
assert tests['physical_model_optimizer_forward']['passed']
protocol=read_json(OUT/'PERFORMANCE_PROTOCOL.json');order=[f'{case}-{repeat}' for case,repeat in protocol['rotation']]
registry=state['engineering_scopes']['framework_efficiency_v2'];completed=registry.get('completed_performance_cases',[])
assert not registry.get('user_stop'), 'A user engineering stop cannot be cleared by registering another case'
assert identity==order[len(completed)],'Preserve frozen case rotation; collect prior actual result first'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
manifest=read_json(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json')
marker=OUT/'performance-route-installed.json'
if args.repair_id:
    assert args.repair_id in ('BOOTSTRAP_RAW_BLOB_01','FIXTURE_SUMMARY_02','PUBLIC_CATALOG_03','NETWORK_DRAIN_04') and identity=='baseline4-0'
    repair=OUT/'repairs'/args.repair_id
    boot=args.repair_id=='BOOTSTRAP_RAW_BLOB_01'
    drain=args.repair_id=='NETWORK_DRAIN_04'
    proof_name='terminal-bootstrap-proof.json' if boot else 'terminal-drain-proof.json' if drain else 'terminal-preparation-proof.json'
    proof=read_json(repair/proof_name)
    if boot:assert proof['actual_readonly_reconciliation']['no_service_created'] and proof['actual_readonly_reconciliation']['PPO_steps']==0
    elif drain:assert proof['actual_readonly_reconciliation']['post_update_checkpoint_retained'] and proof['actual_readonly_reconciliation']['disposable_engineering_positive_update'] and proof['actual_readonly_reconciliation']['new_scientific_decisions']==0
    else:assert proof['actual_readonly_reconciliation']['no_PPO_or_model_initialization'] and proof['complete_staged_inputs_reusable']
    old=read_json(repair/'before/PERFORMANCE_CANDIDATE_MANIFEST.json')
    for name,digest in old['integration_targets'].items():assert sha256(ROOT/name)==digest,name
    for name,digest in manifest['integration_targets'].items():
        data=(OUT/'performance-route'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==digest
        (ROOT/name).write_bytes(data)
    catalog=args.repair_id=='PUBLIC_CATALOG_03'
    atomic_json(repair/'mitigation.json',dict(at=utcnow(),failed_run_id=proof['failed_run_id'],prior_attempt=1,
        root_cause=("Raw input rows omitted expanded_bytes required by inherited Agent.chunk; no service or PPO started." if boot else "The local async archive default 600-second drain is shorter than measured real controller transfer; the run failed after a disposable engineering PPO update, with v12 and two index points retained." if drain else "The exact Python source packet omitted the public catalog data needed by RLFeatures before actor construction." if catalog else "The compact fixture summary omitted fields consumed by compact_record during first-row preparation; no actor/optimizer initialized."),
        mitigation=('Explicit expanded_bytes=0 for raw blobs; test actual generated manifest with inherited chunk before relaunch.' if boot else 'Bound both old/new engineering drains to the remaining immutable new ticket time with unchanged stop, lease, capacity and complete-ACK guards. Preserve failed v12 state and costs; a new fixed-fixture measurement is not a scientific experiment rollback.' if drain else 'Reuse the SHA-bound existing server catalog through a paced, owned-root copy; require an exact physical packet test of real features, model, complete optimizer and 48 frozen forwards before issuing another ticket.' if catalog else 'Parse the complete original verified summary bytes before compact_record; test the actual run_one input-preparation boundary with the same compact metadata shape.'),
        additional_correctness_fix='Copy sealed bytes to the transfer namespace so archiving never changes source ctime through hardlinks.',
        targeted_tests=ref(OUT/'performance-route-tests.json'),terminal_proof=ref(repair/proof_name),
        preserved_original_failure_seconds=proof['failed_attempt']['seconds'],old_ticket_or_failure_reinterpreted=False,
        actual_new_targets=manifest['integration_targets']))
if not marker.exists():
    before=OUT/'before-performance-activation';before.mkdir(exist_ok=False)
    previous=read_json(OUT/'CANDIDATE_MANIFEST.json')
    files=list(previous['integration_targets'])+['research/autonomy/state.json','research/autonomy/policy.json',
        'research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md','research/autonomy/current-goal-revision.json']
    saved={}
    for name in files:
        source=ROOT/name
        if name in previous['integration_targets']:assert sha256(source)==previous['integration_targets'][name],name
        dest=before/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(source.read_bytes());saved[name]=ref(dest)
    for name,digest in manifest['integration_targets'].items():
        data=(OUT/'performance-route'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==digest
        (ROOT/name).write_bytes(data)
    policy=read_json(ROOT/'research/autonomy/policy.json');policy['policy_version']='2026-10-29-v6-framework-v2-server-fixed-replay-engineering'
    policy['forward_engineering_scopes']['framework_efficiency_v2'].update(
        fixed_replay_after_complete_CPU_gate=True,disposable_engineering_optimizer_updates_allowed=True,
        new_scientific_training=False,formal_training_route_enabled=False,
        finite_measurement_window_seconds=4800,protocol=ref(OUT/'PERFORMANCE_PROTOCOL.json'))
    atomic_json(ROOT/'research/autonomy/policy.json',policy)
    note='''\n\nFramework v2 CPU 差异验收已取得真实退出码0，三次提交、两个恢复点及独立冷进程逐字段一致（104 pending/12 league/16引用）。后续仅按已冻结 `engineering/framework-v2-server-20261029/PERFORMANCE_PROTOCOL.json` 执行旧0/新0/新1/旧1四个服务器CPU固定回放工程案例。每例复用48完整BO3/8203决策，允许在一次性工程副本中重放原PPO更新，不新增科学训练量、不修改TR12或LM02模型/结果。保持3CPU/32GiB、4MiB/s、真实回传完整字节与ACK；每张新票据4800秒为具体测量载荷的安全窗口。原费用和失败保留；一次性输入补缺、前一CPU恢复点归档、失败成本单列并全部入账，不混入有利的单臂速度。GPU/AMP/native并行仍未验收，正式科学训练路线保持关闭。工程执行使用active_job标记，科学全局状态保持stopped_by_user。\n'''
    goal=ROOT/'research/autonomy/CURRENT_GOAL.md';goal.write_bytes(goal.read_bytes()+note.encode('utf-8'))
    agents=ROOT/'AGENTS.md';text=agents.read_text(encoding='utf-8');text=text.replace('不授权科学训练。先读','工程固定回放可在隔离副本重放原PPO，科学新增量为零，不授权科学训练。先读',1);agents.write_bytes(text.encode('utf-8'))
    atomic_json(marker,dict(at=utcnow(),installed_sources=manifest['integration_targets'],before=saved,
        policy=ref(ROOT/'research/autonomy/policy.json'),goal=ref(goal),AGENTS=ref(agents),
        formal_training_route_enabled=False,scientific_results_or_originals_changed=False))
for name,digest in manifest['integration_targets'].items():assert sha256(ROOT/name)==digest,name
for name,digest in manifest['source_files'].items():assert sha256(ROOT/name)==digest,name
config=read_json(OUT/'performance-baseline4-0.config.prepared.json');spec=config['framework_v2_acceptance'];spec.update(case=args.case,repeat=args.repeat)
if args.reuse_inputs_from:
    source=ROOT/'runs'/args.reuse_inputs_from;terminal=read_json(source/'remote-terminal.json');source_config=read_json(source/'config.json')
    passed=read_json(source/'metrics.json').get('framework_v2_fixed_replay_accepted') if (source/'metrics.json').exists() else False
    preparation=None
    if not passed:
        evidence=OUT/'repairs/FIXTURE_SUMMARY_02/terminal-preparation-proof.json';preparation=read_json(evidence)
        assert preparation['failed_run_id']==source.name and preparation['complete_staged_inputs_reusable']
        assert preparation['actual_readonly_reconciliation']['no_PPO_or_model_initialization']
        assert preparation['source_manifest_sha256']==sha256(source/'remote-training-manifest.json')
    assert terminal['service_properties']['ControlGroup']==''
    if passed:assert terminal['service_properties']['ExecMainStatus']=='0'
    else:assert terminal['service_properties']['ExecMainStatus']=='1'
    assert source_config['framework_v2_acceptance']['input_manifest_sha256']==spec['input_manifest_sha256']
    spec['input_source_job']={k:terminal[k] for k in ['run_id','lease_epoch','identity','unit']}
    spec['input_source_job']['manifest_sha256']=sha256(source/'remote-training-manifest.json')
    if preparation:spec['input_source_job']['validated_preparation_evidence']=ref(evidence)
    spec.pop('prior_CPU_recovery',None)
elif identity!='baseline4-0':raise ValueError('Subsequent cases reuse the existing complete staged original inputs')
directory=OUT/'performance-receipts';directory.mkdir(exist_ok=True)
suffix={'BOOTSTRAP_RAW_BLOB_01':'-repair-01','FIXTURE_SUMMARY_02':'-repair-02','PUBLIC_CATALOG_03':'-repair-03','NETWORK_DRAIN_04':'-repair-04'}.get(args.repair_id,'')
config_path=OUT/f'performance-{identity}{suffix}.config.json';receipt_path=directory/f'{identity}{suffix}.activation.json'
assert not receipt_path.exists(),'A previous registered case must be reconciled rather than overwritten'
atomic_json(config_path,config)
receipt=dict(at=utcnow(),status='CPU_fixed_replay_case_registered_not_completed',engineering_only=True,
    TR12_resume=False,LM02_resume=False,new_scientific_training=False,formal_training_route_enabled=False,
    candidate_manifest_sha256=sha256(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json'),
    workload_sha256=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
    engineering_window_seconds=4800,CPU_acceptance_evidence=ref(OUT/'CPU-acceptance.json'),
    actual_environment_evidence=ref(OUT/'current-environment-evidence.json'),
    forward_authority=ref(OUT/'authorization.json'),original_CPU_registration=ref(OUT/'activation-receipt.json'),
    current_controller_derived_source=ref(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json'),
    protocol=ref(OUT/'PERFORMANCE_PROTOCOL.json'),case=identity,prepared_config=ref(config_path),
    windows_are_new_finite_engineering_endpoints_not_old_ticket_extensions=True,
    same4MiB_configuration=True,new_paid_resources=False)
if args.repair_id:receipt['failure_mitigation']=ref(OUT/'repairs'/args.repair_id/'mitigation.json')
atomic_json(receipt_path,receipt)
previous={'receipt_path':registry['receipt_path'],'receipt_sha256':registry['receipt_sha256']}
registry.setdefault('receipt_history',[]).append(previous)
registry.update(active=True,user_stop=False,completed=False,receipt_path=ref(receipt_path)['path'],receipt_sha256=sha256(receipt_path),
    current_performance_case=identity,formal_training_route_enabled=False,CPU_difference_passed=True)
state.update(updated_at=utcnow(),next_action=f'Execute only framework v2 fixed CPU engineering case {identity}; TR12 and LM02 remain ended.')
state['current_goal_document']=ref(ROOT/'research/autonomy/CURRENT_GOAL.md')
state['current_goal_revision_receipt']=ref(receipt_path);atomic_json(ROOT/'research/autonomy/state.json',state)
latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),budget_snapshot=copy.deepcopy(state['budget_used']),next_action=state['next_action'])
latest['independent_framework_v2_engineering'].update(status='CPU_fixed_replay_registered',current_case=identity,
    receipt=ref(receipt_path),config=ref(config_path),TR12_resume=False,LM02_resume=False)
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
atomic_json(ROOT/'research/autonomy/current-goal-revision.json',dict(at=utcnow(),revision='framework-v2-server-fixed-replay-20261029',
    current_goal=ref(ROOT/'research/autonomy/CURRENT_GOAL.md'),receipt=ref(receipt_path),
    previous_revision=ref(OUT/'before-performance-activation/research/autonomy/current-goal-revision.json'),
    goal_id=state['goal_id'],observed_platform_status='paused',platform_status_mutated=False,
    new_goal_or_controller_created=False,to_thread_id=state['controller_thread_id'],policy_current_sha256=sha256(ROOT/'research/autonomy/policy.json')))
from ptcg_lab.framework_v2_scope import admit
from ptcg_lab.shared_server_safety import validate_shared_server_job
assert admit(ROOT,config,state);validate_shared_server_job(ROOT,config,state)
print({'case':identity,'registered':True,'real_admission_passed':True,'scientific_status':state['status'],
    'requested_window_seconds':4800,'missing_only_input_uploads':0 if args.reuse_inputs_from else 95,
    'target_server':'original authorized192.0.2.1/HDD2 private project root',
    'config':config_path.relative_to(ROOT).as_posix()})
