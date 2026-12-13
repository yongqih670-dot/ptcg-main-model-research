"""Seal actual static delivery and explicit nonexecution; never seals acceptance."""
import ast,datetime as dt,difflib,hashlib,itertools,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;V1=ROOT.parents[1];PROJECT=ROOT.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def put(name,value):
 p=ROOT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def main():
 if (ROOT/'DELIVERY.json').exists():raise ValueError('Already sealed')
 parent=read(V1/'DELIVERY.json')
 for row in parent['files']:assert sha(V1/row['path'])==row['sha256'],row['path']
 assert sha(V1/'DELIVERY.json')=='53f9d5807ab247643ad04c74b5f20a6574915744c0059e9e4bea2f7f87889380'
 source=read(ROOT/'SOURCE_AUDIT.json');changes=[];patch=[];reverse=[];unchanged=[];drift=[]
 for row in source['files']:
  if sha(PROJECT/row['path'])!=row['accepted_snapshot_sha256']:drift.append(row['path'])
 for p in sorted((ROOT/'candidate').rglob('*.py')):
  name=p.relative_to(ROOT/'candidate').as_posix();b=ROOT/'baseline'/name
  if b.exists() and sha(b)==sha(p):unchanged.append(name);continue
  old=b.read_text('utf-8-sig').splitlines(True) if b.exists() else [];new=p.read_text('utf-8-sig').splitlines(True)
  patch.extend(difflib.unified_diff(old,new,fromfile='a/'+name if b.exists() else '/dev/null',tofile='b/'+name))
  reverse.extend(difflib.unified_diff(new,old,fromfile='a/'+name,tofile='b/'+name if b.exists() else '/dev/null'))
  changes.append({'path':name,'baseline_sha256':sha(b) if b.exists() else None,'candidate_sha256':sha(p)})
 folder=ROOT/'patches';folder.mkdir(exist_ok=True)
 (folder/'forward.patch').write_text(''.join(patch),encoding='utf-8');(folder/'reverse.patch').write_text(''.join(reverse),encoding='utf-8')
 put('patches/MANIFEST.json',{'changes':changes,'unchanged':unchanged,'source_drift':drift,'production_patch_applied':False,
   'apply_rule':'Only an exact-hash new disposable source tree, after controller registration; no fuzzy patch. Training template must carry framework_candidate_switches unchanged through manifest.training_config and tr17_prepare deepcopy.',
   'rollback':'All five flags false restores baseline paths; rebuild exact baseline overlay to remove code. Preserve results/fees; resume only same latest full scientific state.'})
 parsed=[];tests=[]
 for p in ROOT.rglob('*.py'):
  if 'reports' in p.relative_to(ROOT).parts:continue
  tree=ast.parse(p.read_text('utf-8-sig'),filename=str(p));parsed.append(p.relative_to(ROOT).as_posix())
  if p.parent.name=='tests':
   tests.extend(n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'))
 put('reports/STATIC_CHECKS.json',{'status':'PASS_SYNTAX_AND_SOURCE_INVENTORY_ONLY','files':parsed,'defined_tests':tests,
  'dynamic_tests_passed_this_revision':0,'parent_inventory_entries_reverified':len(parent['files']),'parent_original_hash_preserved':True,
  'scope':'AST syntax and exact small source bytes only; no runtime or correctness claim.'})
 current=read(ROOT/'reports/LOCAL_CHECKS.json');assert current['status']=='NOT_RUN'
 put('reports/DYNAMIC_CHECK_STATUS.json',{'status':'NOT_RUN_RESOURCE_ADMISSION','evidence':current['latest_receipt'],
  'reason':'Actual available RAM below mandatory 8 GiB; no worker started. First observation 6.04 GiB, last static probe 6.34 GiB.',
  'defined_tests':len(tests),'inherited_v1_passes':14,'inherited_v1_passes_do_not_certify_modified_code':True,
  'component_counts_or_times':None,'scientific_payloads_loaded':0,'no_automatic_wait_or_retry':True})
 names=['action_map','replay_layout','sequence_index','outbox_index','checkpoint_reference_plan']
 put('SWITCH_MATRIX.json',{'defaults':dict.fromkeys(names,False),'combinations':[{k:v for k,v in zip(names,bits)} for bits in itertools.product((False,True),repeat=5)],
  'test':'tests/test_v2.py::test_32_switch_combinations_A_B_outputs_and_layout_invalidation','status':'IMPLEMENTED_NOT_RUN',
  'bounds':{'action_map':'256 entries / 1 MiB charged entries','replay_layout':'16 entries / 1 MiB metadata only; no strong array/model references',
    'sequence_index':'one full-content group key / 1 MiB; no permutation, cursor or RNG cached','outbox_index':'one call, <=4096 rows/references, discarded on return/error','checkpoint_reference_plan':'one synchronous save only; no cross-save evidence reuse'},
  'invalidations':'Mapping full bytes; complete identity/order/selection/array layout; full sequence groups; outbox list/row identity/fingerprint; each save. Numerical rows/masks are always read live.'})
 hot=read(V1/'reports/HOTSPOT_AUDIT.json')
 put('reports/HOTSPOT_DECOMPOSITION.json',{'existing_small_timing_evidence':hot['observations'],
  'measured_subcategory_times':None,'instrumentation':'instrumentation.py, same wrapper set for both variants; existing monotonic exclusive Timer, nonadditive inclusive spans and separately bounded overhead calibration.',
  'actual_call_paths':[
   {'category':'driver_control_and_journal','path':'tr17_train.safe_point/progress -> shutdown.check, control.wait, outbox.pending/backpressure; save -> advance_native_state -> complete series/ACK scan + archive_state validation; phase base also contains unattributed work','conclusion':'Residual cannot be assigned wholesale to disk. Existing control/journal/outbox JSON caches already enabled.'},
   {'category':'storage_capacity_admission','path':'bounded_io.WriteContext.atomic_write -> server_workspace.admit -> storage_profile.load + observed_bytes -> full logical_bytes on cache expiry, retained-root ownership + bytes; disk_usage each admission','conclusion':'Keep original 10s/256MiB envelope, fresh free-space/owner checks, Native capacity reconciliation. No TTL extension, no capacity_transaction activation.'},
   {'category':'checkpoint_save_total','path':'NativeCheckpoints.save -> reconcile, pending_digests twice, checked/stage every required ref, full semantic hash, version/revision-dependent model write, tail/manifest commit, cadence fsync','conclusion':'Only pure duplicate pending map construction reduced from 2 to 1 per save; all identity/full hash/ACK/semantic/fsync/cadence remain.'},
   {'category':'outbox_reference_graph_queue','path':'queue_recovery reuses rows but queue performs next(...) over rows for each object; set(todo)-done and first-unseen scan repeat','conclusion':'Single-call row dictionary + FIFO newly discovered references; identical first-occurrence/order/keepalive and fresh object checks. Synthetic operation counter script prepared, no measured speedup.'}],
  'analytical_not_measured':{'existing_rows_N':'N(N+1)/2 row comparisons for an ordered all-existing queue','indexed_rows_N':'N construction visits + N dictionary lookups, plus unchanged gates','end_to_end_gain':None},
  'performance_gate_status':'UNFROZEN_NOT_RUN; neither component analysis nor old29.09% establishes15%.'})
 put('reports/NOT_ADOPTED.json',{'items':[
  {'proposal':'control event directory cache','decision':'NOT_ADOPTED','evidence':'TrainingControl.event appends after every enumeration, invalidating the directory signature before the next event. Extra identity calls offer no assured hits. Explored patch retained in evaluated_not_adopted; excluded from candidate flags/code.'},
  {'proposal':'skip or amortize real capacity scans / enable capacity_transaction','decision':'NOT_ADOPTED','evidence':'No proof of all concurrent writers and exact reservations for this new scope; changing freshness/headroom would weaken admission.'},
  {'proposal':'cache full model semantic digest by revision','decision':'NOT_ADOPTED','evidence':'RNG/tail/partial optimizer state may change independently; full semantic state hash remains.'},
  {'proposal':'memoize ACK-valid or stop/pause values across calls','decision':'NOT_ADOPTED','evidence':'Missing/replaced ACK and new stop commands must remain visible; original fresh checks retained.'},
  {'proposal':'precopy full rollout tensors or cache hidden/gradient-dependent state','decision':'NOT_ADOPTED','evidence':'Large real payload memory unknown and hidden/learned-state reuse changes BPTT. New layout cache holds only metadata.'}]})
 put('interfaces/REQUEST_SCHEMA.json',{'schema_version':2,'scope':'TR17-framework-candidate-v2-20261106',
  'required':{'schema':'literal2','scope':'literal scope','config':'project-relative path+SHA256','controlled_entry':'scripts/run_experiment.py path+SHA256',
    'label':'new candidate-* <=48 chars','wall_seconds':'integer 1..86400; bounded by new capability','project_python':'project-owned executable',
    'execution_capability':'new independently registered controller path+SHA256; absent for offline dry-run'},
  'configuration':'engineering_only=true,new_scientific_training=false,maximum_attempts=1; closed TR17 forward_phase/authority and old fixed104 CPU acceptance forbidden.',
  'receipt':'Original run_id from controlled stdout only; exact config, one attempts.json, actual exit code, complete metrics, explicit zero science; preserve failure, missing run ID or mismatched receipt; never infer latest state or retry.',
  'entry_compatibility':'Current TR17-only wrapper and old v2 CPU route cannot be reused. New forward engineering route must be registered and actually accepted by the sole controller; adapter does not alter or bypass their closed-stage guards. Native/GPU route acceptance is NOT claimed by dry-run.'})
 put('interfaces/REQUEST_TEMPLATE.json',{'schema':2,'scope':'TR17-framework-candidate-v2-20261106','config':None,'controlled_entry':None,
  'label':'candidate-FILL-FROZEN-CASE','wall_seconds':None,'project_python':None,'execution_capability':None,'status':'UNREGISTERED_NOT_EXECUTABLE'})
 put('interfaces/INPUT_MANIFEST_DRAFT.json',{'status':'UNFROZEN_NOT_RUN','A':{'real_complete_BO3':None,'accepted_model_ref':None,'partial_state_ref':None},
  'B':{'real_complete_BO3':None,'accepted_model_ref':None,'partial_state_ref':None,'long_complete_games':None},
  'shared':{'native_engine_manifest':None,'environment_hardware':None,'two_cold_points':None,'archive_full_hash_ACK_catalog':None,'expected_PPO_indices':None},
  'implementation':'interfaces/replay_adapter.py calls original ppo_step and transaction next/ack on frozen indices; guard/commit/full ACK callbacks mandatory, distinct two reliable points, stop on errors. Native Engine sampling and all full-input parity remain required actual evidence.',
  'science_credit':0,'no_engineering_checkpoint_adoption':True})
 protocol=read(V1/'PERFORMANCE_PROTOCOL_DRAFT.json');protocol['candidate_revision']='v2_20261106T090400Z';protocol['new_switches']=names
 protocol['status']='UNFROZEN_NOT_RUN';protocol['implementation_dependency']='New sole-controller forward engineering route/capability, latest drift and source binding; current closed TR17/old104 CPU scopes explicitly rejected.'
 put('PERFORMANCE_PROTOCOL_DRAFT.json',protocol)
 items=[
  ('action mapping cache v1','已实现并轻量验证','首版14项仅证明首版；本次组合修改尚未运行。', 'v1/reports/LOCAL_CHECKS.json'),
  ('outbox row index and graph FIFO','已实现待真实载荷验证','实际源码接入；新轻量检查因RAM未执行，禁止启用。','candidate/ptcg_lab/tr17_candidate_queue.py'),
  ('A/B immutable metadata layout + full game index','已实现待真实载荷验证','不缓存数值/hidden/梯度；5开关32组合与A/B契约测试已写，未运行。','candidate/ptcg_lab/tr17_candidate_layout.py'),
  ('within-save reference plan','已实现待真实载荷验证','重复纯引用表2次变1次；所有持久性和完整哈希门禁保留；未运行。','candidate/ptcg_lab/framework_v2_training.py'),
  ('same host instrumentation','已实现待真实载荷验证','完整调用链定位，互斥+嵌套计时及开销校准，未运行。','instrumentation.py'),
  ('controlled CLI and finite replay adapters','已实现待真实载荷验证','实际参数/回执接口、默认dry-run、差异/退出错误传播、独立有限PPO回放适配均完成；本地stub测试未运行，原入口新权限路由未验收。','interfaces/controlled_adapter.py'),
  ('control/capacity/ACK/model digest alternatives','已评估不采用','详见NOT_ADOPTED，未凑数量、不弱化保护。','reports/NOT_ADOPTED.json'),
  ('new local fixture execution','必须等待资源或生产窗口','>=8GiB可用内存，单核2GiB以及剩余普通额度；不自动等待。','reports/DYNAMIC_CHECK_STATUS.json'),
  ('native/CUDA/full payload/2 cold/real transport','必须等待资源或生产窗口','原控制器在TR17两臂+9750封存后登记新有限工程窗口；1e-4/5e-6/800s/240s+高水位不变。','reports/ACCEPTANCE_MATRIX.json'),
  ('eight-case performance and production integration','必须等待资源或生产窗口','两臂各B/C/C/B；端到端15%/A5%及资源门槛，未冻结未测，不启用。','PERFORMANCE_PROTOCOL_DRAFT.json')]
 put('WORK_INVENTORY.json',{'items':[{'item':a,'category':b,'status_detail':c,'evidence':d} for a,b,c,d in items]})
 put('reports/ACCEPTANCE_MATRIX.json',{'old_v1_results_retained':14,'new_dynamic_tests':0,'prepared_test_methods':len(tests),
  'new_status':'NOT_RUN_RAM_BELOW_8GiB','static_syntax':'PASS','source_bytes_preserved':'PASS','native':'NOT_RUN','CUDA':'NOT_RUN','two_real_cold_points':'NOT_RUN',
  'full_payload_parity':'NOT_RUN','real_entry_registration':'NOT_AUTHORIZED_NOT_ACCEPTED','component_operation_counts':'SCRIPT_PREPARED_NOT_RUN','eight_cases':'UNFROZEN_NOT_RUN'})
 elapsed=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat('2026-11-06T09:04:00+00:00')).total_seconds()
 charged=math.ceil(elapsed+30)
 put('reports/COST_LEDGER.json',{'aggregation_id':'TR17-candidate-v2-20261106T090400Z','status':'LOCAL_SEALED_PENDING_SINGLE_CONTROLLER_AGGREGATION',
  'observed_preparation_wall_seconds':elapsed,'conservative_CPU_seconds':charged,'CPU_hours':charged/3600,'GPU_seconds':0,'science_credit':0,
  'method':'Whole continuation wall including static preparation, rounded to second plus30s closeout. Dormant gap between versions excluded.',
  'previous_v1_CPU_seconds_unchanged':1440,'cumulative_CPU_seconds':1440+charged,'previous_v1_test_job_seconds':24.157000000064727,
  'new_test_job_seconds':0,'cumulative_test_job_seconds':24.157000000064727,'cumulative_test_job_limit_seconds':1800,
  'initial_outside_entire_main_CPU_and_final_reserves_seconds':2715.0380999167564,'within_initial_conservative_ordinary_margin':1440+charged<=2715.0380999167564,
  'failed_static_patch_receipt':'reports/PATCH_FAILURE_001.json','resource_denial_receipt':current['latest_receipt'],
  'previous_ledger_reference':{'path':str((V1/'reports/COST_LEDGER.json').relative_to(PROJECT)),'sha256':sha(V1/'reports/COST_LEDGER.json')},
  'global_ledgers_modified':False,'aggregation':'Add only this revision charged CPU once; v1 total is reference, not a new charge. No new tickets/servers/waits.'})
 handoff=f'''框架优化续作 v2：实现包已封存；新动态检查尚未执行，所有开关关闭。

首版完整188项清单与DELIVERY原哈希已复核，0.400 CPU小时及全部失败原样保留。本轮只写此版本目录，未接触生产源码、科学账本、锁、服务器或GPU。

本轮完成：归档队列一次性索引和有序引用队列，保存内纯引用表复用，A/B布局与完整小局索引缓存，保留首版动作映射。五个开关默认false，缓存均有界且可丢弃；数值行实时读取，不保留hidden/梯度/参数。补齐同仪表细分计时、真实受控CLI/回执适配和固定输入有限PPO适配器、32组合及故障测试、完整正反补丁。

现有阶段计时只能证明大类占比。已追到真实函数和重复工作；没有把driver残差臆归磁盘，没有声称组件或端到端收益。控制事件目录缓存因每次追加失效不采用；容量扫描/停止/ACK刷新、模型语义全哈希、FP32 CPU参考主干、800秒完成间隔及>=240秒高水位reserve全部保留。

动态准入实际拒绝：可用内存6.0—6.34GiB，低于8GiB；worker未启动。已准备{len(tests)}个测试方法，本轮通过数0。首版14项不能替代本版验证。AST语法和源码清单静态检查完成，所有未测项见ACCEPTANCE_MATRIX。

当前独立可完成的代码/适配/脚本/请求回执schema/回退材料已交付。原run_experiment.py参数和原始attempts/metrics绑定已实现，不借用会写旧TR17账本的包装器。新的native A/B权限路由必须由唯一研究控制器前向登记并实际验收；现有TR17-only和旧104决策CPU路由不能冒充已适配，本包明确拒绝。此处无权限绕过、票据签发或自动触发。

本地命令（D:/project）：
 .\\.venv\\Scripts\\python.exe -B research/framework_optimization/tr17_candidate_20261106/revisions/v2_20261106T090400Z/benchmarks/local_checks.py
 默认仅计划；未来显式加--run仍需累计额度/实时内存门禁，不清零首版24.157秒。
 .\\.venv\\Scripts\\python.exe -B research/framework_optimization/tr17_candidate_20261106/revisions/v2_20261106T090400Z/interfaces/controlled_adapter.py
 默认离线；--request只构造真实入口命令；--execute额外要求唯一控制器的新执行能力/票据/资源/封存绑定，本轮未授权。

未来全量：先TR17两臂及原9750 BO3封存，再绑定新代码漂移、原科学输入、真实环境、独立工程路由/窗口，完成native/CUDA/两点冷恢复/partial/全量ACK后，按两臂各baseline/candidate/candidate/baseline八案执行。B端到端>=15%且A退化<=5%、其余资源门槛不变。测试未过不得启用，工程checkpoint不得进入科学。

回退：五个开关关闭；精确reverse.patch或重建baseline，仅在隔离树进行，保留全部原结果和费用。无后台worker、轮询或自动等待。
本轮保守CPU计费{charged/3600:.6f}小时，GPU0；累计CPU{(1440+charged)/3600:.6f}小时。按本轮aggregation_id仅追加一次，主账本未改。
'''
 (ROOT/'HANDOFF.txt').write_text(handoff,encoding='utf-8')
 put('DELIVERY_STATUS.json',{'status':'IMPLEMENTED_PENDING_BOUNDED_LOCAL_AND_REAL_ACCEPTANCE','new_dynamic_checks':'NOT_RUN_RESOURCE_GATE',
  'default_enabled':False,'production_or_server_changed':False,'source_drift':drift,'no_background_worker':True,'work_inventory':'WORK_INVENTORY.json'})
 files=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(ROOT.rglob('*')) if p.is_file()]
 put('DELIVERY.json',{'revision':'v2_20261106T090400Z','files':files,'parent_delivery_sha256':sha(V1/'DELIVERY.json'),
  'total_bytes':sum(x['bytes'] for x in files),'dynamic_status':'NOT_RUN_RAM_GATE','static_status':'PASS_SYNTAX_SOURCE_ONLY','source_drift':drift,'CPU_seconds':charged,'GPU_seconds':0})
 print(json.dumps({'files':len(files),'static_parsed':len(parsed),'prepared_tests':len(tests),'dynamic':'NOT_RUN','CPU_seconds':charged,'cumulative_CPU_seconds':1440+charged,'bytes':sum(x['bytes'] for x in files),'drift':drift}))
if __name__=='__main__':main()
