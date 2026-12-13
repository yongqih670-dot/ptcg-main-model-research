"""Append-only revised acceptance conclusion, evidence inventory and costs."""
import ast,datetime as dt,difflib,hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;V1=ROOT.parents[1];V2=ROOT.parent/'v2_20261106T090400Z';PROJECT=ROOT.parents[4]
START=dt.datetime.fromisoformat('2026-11-06T15:14:20+00:00')
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(2**20):h.update(b)
 return h.hexdigest()
def put(name,value):
 p=ROOT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def ref(p):return {'path':p.relative_to(PROJECT).as_posix(),'sha256':sha(p)}
def interval(path,seconds,end=None):
 end=path.stat().st_mtime if end is None else end
 return (max(START.timestamp(),end-seconds),end)
def union_seconds(intervals):
 total=0.;end=None
 for a,b in sorted(intervals):
  if end is None or a>end:total+=b-a;end=b
  elif b>end:total+=b-end;end=b
 return total

def main():
 if (ROOT/'DELIVERY.json').exists():raise ValueError('Already sealed; use a new supplement')
 for parent in (V1,V2):
  delivery=read(parent/'DELIVERY.json')
  for row in delivery['files']:assert sha(parent/row['path'])==row['sha256'],row['path']
 assert sha(V1/'DELIVERY.json')=='53f9d5807ab247643ad04c74b5f20a6574915744c0059e9e4bea2f7f87889380'
 assert sha(V2/'DELIVERY.json')=='60cf947e7e010d7abd026d469e19b59e9f7e2b22e823f7b4a2d615518caab2b7'
 local=read(ROOT/'reports/LOCAL_CHECKS.json');assert local['status']=='PASS' and len(local['tests'])==21
 cpu_cases=[]
 for path in sorted((ROOT/'reports').glob('tr17-candidate-v3-cpu-*/stdout.json')):
  d=read(path);s=d.get('summary') or {};cpu_cases.append((path,d,s))
 latest_cpu=next((x for x in reversed(cpu_cases) if x[2].get('retained_capacity_negative_checks')=='PASS'),None);assert latest_cpu
 assert latest_cpu[2]['status']=='PASS' and len(latest_cpu[2]['tests'])==21
 assert latest_cpu[2]['case_guard_result']['status']=='PASS'
 full_dir=ROOT/'reports/tr17-candidate-v3-gpu-20261106T153339Z-2a45595c7e';full=read(full_dir/'stdout.json');s=full['summary'];assert s['status']=='PASS'
 supplements=[]
 for path in sorted((ROOT/'reports').glob('tr17-candidate-v3-gpu-*/stdout.json')):
  d=read(path)
  if (d.get('summary') or {}).get('mode')=='read_only_distribution_supplement' and d['summary']['status']=='PASS':supplements.append((path,d))
 assert supplements;prob_path,prob=supplements[-1]
 errors={k:max(p['errors'][k] for c in prob['summary']['cases'] for p in c['points']) for k in ('probabilities','selected_joint_logp','values')}
 assert all(v<=1e-4 for v in errors.values())
 cold=[p for c in s['cases'] for p in c['fresh_process_cold']];assert len(cold)==8
 maximum_cold=max(p['next_step_max_error'] for p in cold);assert maximum_cold<=5e-6
 archive_path=full_dir/'archive-attempt-001/archive-receipt.json';archive=read(archive_path)
 assert archive['status']=='PASS' and archive['independent_all_raw_SHA256'] is True
 bundle=archive_path.parent/'full-engineering-bundle.tar.gz';assert sha(bundle)==archive['bundle_sha256']
 timing=read(ROOT/'reports/GPU_TIMING_AUDIT.json');assert timing['maximum_reliable_gap_seconds']<=800
 assert all(r['upper_bound_seconds']<=60 for r in timing['cases'])
 old_source=read(V2/'SOURCE_AUDIT.json');drift=[]
 for row in old_source['files']:
  p=PROJECT/row['path'];observed=sha(p)
  if observed!=row['accepted_snapshot_sha256']:drift.append({'path':row['path'],'baseline':row['accepted_snapshot_sha256'],'working':observed})
 runtime=PROJECT/'research/autonomy/activations/TR17-full-scheme-AB-20261104/TR17-runtime-57414355641940788510.json'
 assert sha(runtime)=='49b6916e84481e9283693598b4028ffd015a3be2a2c509cdd9ff0de16d53bc69'
 actual_run_manifest=read(PROJECT/'runs/20261106T023603Z_tr17-b-science-006_fd494d/remote-training-manifest.json')
 actor=[]
 for name in ('model.py','buffers.py','cards.py'):
  relative='agents/learned/tr17-b-fork-v107/ptcg/rl/'+name
  expected=next(v['sha256'] for v in actual_run_manifest['file_map'] if v['path']==relative)
  observed=sha(PROJECT/relative);assert observed==expected
  actor.append({'path':relative,'sha256':observed,'actual_accepted_run_file_map_bound':True})
 put('reports/SOURCE_AUDIT.json',{'parent_V1':ref(V1/'DELIVERY.json'),'parent_V2':ref(V2/'DELIVERY.json'),
  'original_parent_inventory_bytes_verified':True,'accepted_runtime':ref(runtime),'working_drift':drift,'actor_code':actor,
  'production_source_changed_by_this_task':False,'science_policy_state_and_global_cost_ledgers_written':False,
  'shared_job_lock':'Acquired exclusively only when absent for GPU/archival jobs, standard PID/create-time identity, never stolen; released after terminal result. No new research controller.',
  'new_execution_authority':'Direct user2026-11-06: finish21 checks and actual environment acceptance. Existing final reserves and perGPU ceilings unchanged.',
  'formal_native_source_recheck_still_required':True})
 repairs=[
  {'item':'Isolated package import','cause':'Original21 first execution reached a baseline absolute ptcg_lab import inside paced reader.','repair':'Bind both variants only to their isolated package/read module in the fixture; production untouched.','verification':'Windows and Linux21PASS.'},
  {'item':'Dormant time and immutable rechecks','repair':'Preserve sealed version costs; future explicit invocations reserve their own elapsed time. Store a new attempt summary after delivery instead of rewriting old LOCAL_CHECKS.','verification':'Final Windows21PASS; oldV1/V2 inventory unchanged.'},
  {'item':'Actual in-service limits','cause':'Successful transient units are collected, so post-exit properties become default/infinity. cpuset controller file is not delegated.','repair':'Read live memory.max/cpu.max, service InvocationID and PID; verify actual affinity rather than assume a cpuset file exists.','verification':ref(latest_cpu[0])},
  {'item':'60s child-group guard','cause':'First GPU component orchestrator used120s per-case fallback although all actual case bounds were<=52.641s.','repair':'Forward case_guard enforces<=60s and kills the just-created child process group on timeout.','verification':'Actual Linux .5s timeout/descendant testPASS; unchanged GPU math and eight cold results reused; original timings/tickets retained.'},
  {'item':'Retained storage accounting','cause':'Standalone helper originally counted HDD2 only.','repair':'New preflight adds the owner-verified readonly HDD1 copy and enforces unchanged240GiB/free20GiB; same function rejects combined and physical-free overflow.','verification':ref(latest_cpu[0]),'prior_actual_capacity_exceedance_observed':False},
  {'item':'Bounded complete export','cause':'Initial internal160MiB export forecast was smaller than227370643 raw bytes.','repair':'Use original256MiB envelope, stream archive without extracting, full independent per-file hash check; keep failed partial/error and fees.','verification':ref(archive_path)},
  {'item':'Full distribution supplement','cause':'Initial CUDA component report aggregated selected logp/value/entropy and did not report every full action probability. First supplement failed before GPU work in -I import mode.','repair':'Fix isolated import/owned source path; audit each complete conditional distribution at both archived points, zero optimizer steps.','verification':ref(prob_path)}]
 put('reports/REPAIRS_AND_REUSE.json',{'items':repairs,'no_scientific_tolerance_or_PPO_change':True,
  'fixture_setting_note':'Synthetic GPU fixture deliberately uses small d16/layer1/d_c16/d_a8/GRU8, minibatch2 and no KL early stop. This is not a frozen production PPO workload or original checkpoint acceptance.'})
 put('reports/ACCEPTANCE_MATRIX.json',{'items':[
  {'item':'Original21 Windows dynamic checks','status':'PASS','evidence':ref(ROOT/'reports/LOCAL_CHECKS.json')},
  {'item':'Same21 actual Linux environment','status':'PASS','evidence':ref(latest_cpu[0]),'Torch':latest_cpu[2]['Torch'],'NumPy':latest_cpu[2]['NumPy']},
  {'item':'Actual child-group hard stop / retained capacity refusals','status':'PASS','evidence':ref(latest_cpu[0])},
  {'item':'Actual CUDA A/B-style reduced synthetic delta, 4 variants','status':'PASS_COMPONENT_SCOPE','evidence':ref(full_dir/'stdout.json')},
  {'item':'NativeCheckpoints format, full hash ACK and8 fresh-process cold points','status':'PASS_ON_ENGINEERING_FIXTURES','maximum_next_step_error':maximum_cold,'gate':5e-6,'evidence':ref(full_dir/'stdout.json')},
  {'item':'Actual CPU/CUDA full probability / joint logp / value','status':'PASS_ON_ARCHIVED_ENGINEERING_INPUTS','maxima':errors,'gate':1e-4,'evidence':ref(prob_path)},
  {'item':'Full new engineering bytes retained local+server','status':'PASS','evidence':ref(archive_path),'files':archive['files']},
  {'item':'Original native engine, full production model/input and real opponent/history coverage','status':'NOT_RUN_FOR_CANDIDATE','reason':'No original scientific checkpoint/native sampling; current GPU input/architecture/league is a small synthetic fixture.'},
  {'item':'Frozen8-case same-input end-to-end performance','status':'UNFROZEN_NOT_RUN','reason':'Four component correctness cases and row-visits are not the performance protocol.'},
  {'item':'Production adoption','status':'HOLD_DEFAULT_OFF','reason':'Full native/input/interface route acceptance and all performance gates remain required.'}]})
 put('reports/ACCEPTANCE_CONCLUSION.json',{'status':'COMPONENT_CORRECTNESS_AND_REAL_PLATFORM_DELTA_PASS',
  'formal_adoption_status':'HOLD_DEFAULT_OFF','local_unique_checks_passed':21,'actual_Linux_same_checks_passed':21,
  'actual_GPU_index':s['GPU_index'],'GPU_component_cases':4,'fresh_process_cold_points':8,'cold_next_step_max_error':maximum_cold,
  'CPU_CUDA_max_errors':errors,'full_state_candidate_baseline_max_error':max(c['full_state_max_error'] for c in s['baseline_candidate']),
  'maximum_actual_reliable_commit_gap_seconds':timing['maximum_reliable_gap_seconds'],'maximum_allowed_gap_seconds':800,'reserve_floor_seconds':240,
  'raw_new_engineering_archive_bytes':archive['raw_bytes'],'archive_files':archive['files'],'independent_all_raw_hashes':True,
  'correctness_scope':'Actual Windows/Linux and CUDA using original model code with reduced synthetic data/architecture; actual NativeCheckpoints format and synthetic model/Adam/RNG/partial state. Not native game sampling/full production workload.',
  'performance_15_percent':'NOT_DETERMINED','science_credit':0,'production_enabled':False,'all_five_new_flags_default':False,
  'original_science_and_results_preserved':True,'working_source_drift':drift,'remaining':['Full native/production input and controlled route acceptance','Freeze8-case exact inputs/environment/budgets before performance','All formal adoption gates']})
 put('DEFAULT_CONFIG.json',{'framework_candidate_switches':dict.fromkeys(('action_map','replay_layout','sequence_index','outbox_index','checkpoint_reference_plan'),False)})
 protocol=read(V2/'PERFORMANCE_PROTOCOL_DRAFT.json');protocol['candidate_revision']=ROOT.name;protocol['status']='UNFROZEN_NOT_RUN'
 protocol['results']=None;protocol['component_evidence_is_not_performance']=True
 protocol['new_actual_cost_anchors']={'CUDA_reduced_correctness_raw_wrapper_seconds':read(full_dir/'receipt.json')['local_wrapper_wall_seconds'],
  'archive_compressed_bytes':archive['bundle_bytes'],'archive_full_support_seconds':archive['CPU_wrapper_wall_seconds'],
  'cost_rule':'Still use actual frozen native payload/work plus30%; these reduced fixtures do not estimate full PPO or certify15%. Include all original bytes, failures, preparation, ACK/cold/retention time.'}
 put('PERFORMANCE_PROTOCOL_DRAFT.json',protocol)
 changes=[];forward=[];reverse=[]
 for p in sorted((ROOT/'candidate').rglob('*.py')):
  n=p.relative_to(ROOT/'candidate').as_posix();b=ROOT/'baseline'/n
  if b.exists() and sha(b)==sha(p):continue
  before=b.read_text('utf-8-sig').splitlines(True) if b.exists() else [];after=p.read_text('utf-8-sig').splitlines(True)
  forward+=difflib.unified_diff(before,after,fromfile='a/'+n if b.exists() else '/dev/null',tofile='b/'+n)
  reverse+=difflib.unified_diff(after,before,fromfile='a/'+n,tofile='b/'+n if b.exists() else '/dev/null')
  changes.append({'path':n,'before':sha(b) if b.exists() else None,'after':sha(p)})
 (ROOT/'patches').mkdir(exist_ok=True);(ROOT/'patches/forward.patch').write_text(''.join(forward));(ROOT/'patches/reverse.patch').write_text(''.join(reverse))
 put('patches/MANIFEST.json',{'changes':changes,'default_off':True,'production_applied':False,'source_rule':'Exact hashes only; never fuzzy apply to later TR18 or another runtime.'})
 # Logical job intervals; preparation is charged outside their union. Overlap
 # of independent CPU jobs is charged per job, GPU raw wrappers as GPU jobs.
 cpu_jobs=[];gpu_jobs=[];test_seconds=24.157000000064727
 for p in sorted((ROOT/'reports').glob('local-*/receipt.json')):
  d=read(p);sec=d['launcher_wall_seconds'];end=dt.datetime.fromisoformat(d['ended_at']).timestamp()
  cpu_jobs.append((p,sec,interval(p,sec,end),d['status']));test_seconds+=d['worker_wall_seconds']
 for p,d,summary in cpu_cases:
  receipt_path=p.parent/'receipt.json';r=read(receipt_path);sec=r['local_wrapper_wall_seconds'];end=dt.datetime.fromisoformat(r['at']).timestamp()
  cpu_jobs.append((receipt_path,sec,interval(receipt_path,sec,end),summary.get('status','FAIL')));test_seconds+=d['wall_seconds']
 for p in sorted((ROOT/'reports').glob('tr17-candidate-v3-gpu-*/receipt.json')):
  d=read(p);sec=d['local_wrapper_wall_seconds'];gpu_jobs.append((p,sec,interval(p,sec),'PASS' if read(p.parent/'stdout.json').get('summary',{}).get('status')=='PASS' else 'FAIL'))
  test_seconds+=read(p.parent/'stdout.json').get('wall_seconds',sec)
 for p in sorted((ROOT/'reports').rglob('archive-receipt.json')):
  d=read(p);sec=d['CPU_wrapper_wall_seconds'];cpu_jobs.append((p,sec,interval(p,sec),d.get('status','FAIL')));test_seconds+=sec
 for p in sorted((ROOT/'reports').glob('server-readonly*/receipt.json')):
  d=read(p);sec=d['wall_seconds'];end=dt.datetime.fromisoformat(d['at']).timestamp();cpu_jobs.append((p,sec,interval(p,sec,end),'PASS' if d['exit_code']==0 else 'FAIL'))
 now=dt.datetime.now(dt.timezone.utc);elapsed=now.timestamp()-START.timestamp()
 all_windows=[j[2] for j in cpu_jobs+gpu_jobs];exclusive=max(0,elapsed-union_seconds(all_windows))
 # One read-only in-flight GPU status query was made through an exec cell.
 support=1.3760376;CPU_seconds=math.ceil(exclusive+sum(j[1] for j in cpu_jobs)+support+60)
 GPU_seconds=sum(j[1] for j in gpu_jobs)
 entries=[]
 for kind,jobs in [('CPU',cpu_jobs),('GPU',gpu_jobs)]:
  for p,sec,window,status in jobs:
   entries.append({'component_id':hashlib.sha256((p.relative_to(ROOT).as_posix()+sha(p)).encode()).hexdigest()[:20],
    'resource':kind,'seconds':sec,'status':status,'receipt':ref(p),'included_in_version_total':True})
 assert test_seconds<=1800
 put('reports/CUMULATIVE_TEST_USAGE.json',{'cumulative_counted_test_seconds':test_seconds,'maximum_seconds':1800,'includes_previous24_157_seconds':True,
  'conservative_inclusion':'Local workers, actual Linux units, GPU components and all archive attempts included; source/preparation fees separately retained.'})
 put('reports/COST_LEDGER.json',{'aggregation_id':'TR17-framework-candidate-v3-20261106T151420Z','status':'SEALED_LOCAL_PENDING_SINGLE_CONTROLLER_AGGREGATION',
  'started_UTC':START.isoformat(),'observed_until_UTC':now.isoformat(),'whole_observed_wall_seconds':elapsed,
  'exclusive_preparation_wall_seconds':exclusive,'CPU_seconds':CPU_seconds,'CPU_hours':CPU_seconds/3600,'GPU_seconds':GPU_seconds,'GPU_hours':GPU_seconds/3600,
  'previous_versions_CPU_seconds_unchanged':2741,'cumulative_all_versions_CPU_hours':(2741+CPU_seconds)/3600,
  'cumulative_all_versions_GPU_hours':GPU_seconds/3600,'science_credit':0,'shared_wait_exemption_seconds':0,
  'method':'Conservative exclusive whole preparation wall + each logical CPU job wall; GPU raw wrapper wall booked asGPU. Independent overlaps charged per job. Add1.376s in-flight metadata query and60s closeout. Dormant old-version gap excluded; failed jobs/exports retained.',
  'component_receipts':entries,'aggregation_rule':'Add this version total once by aggregation_id. Components are included, not extra. Raw export receipts have a historical shared alias; canonical component IDs above distinguish failure and success.',
  'global_ledger_modified':False,'cumulative_counted_test_seconds':test_seconds,'cumulative_test_limit_seconds':1800})
 put('reports/STATIC_AND_DELIVERY_CHECKS.json',{'source_files_parsed':sum(1 for p in ROOT.rglob('*.py') if ast.parse(p.read_text('utf-8-sig')) is not None),
  'old_V1_V2_original_inventories_verified':True,'all_actual_jobs_terminal':all(d['properties'].get('MainPID')=='0' for _,d,_ in cpu_cases) and all(read(p.parent/'stdout.json')['properties'].get('MainPID')=='0' for p,_,_,_ in gpu_jobs),
  'shared_job_lock_present':(PROJECT/'research/autonomy/job.lock').exists(),'source_drift':drift,
  'local_task_artifact_MiB':sum(p.stat().st_size for p in V1.rglob('*') if p.is_file())/2**20,'server_combined_project_GiB':latest_cpu[1]['capacity_before_bytes']/2**30,
  'HDD1_readonly_GiB':latest_cpu[1]['retained_readonly_capacity_bytes']/2**30,'server_hard_GiB':240,'local_artifact_max_MiB':256})
 text=f'''新版动态及实际平台差异验收：通过（组件范围），五个开关继续关闭。

原21项检查在Windows和实际Linux均通过；补修隔离导入、停工时间计费、在位资源证据、进程组60秒保护、HDD1旧只读副本合计准入与回传器预测。全部旧交付、失败、原票据、费用保留。

实际GPU6四例A/B式基线/候选缩小合成模型通过，原Transformer代码和canonical FP32 CPU主干/CUDA扩展/Adam路径执行。NativeCheckpoints和44个完整哈希ACK、8个新进程冷恢复点通过，下一步最大误差{maximum_cold:.17g}，门槛仍5e-6。补充全动作概率/联合logp/value最大误差分别{errors['probabilities']:.17g}/{errors['selected_joint_logp']:.17g}/{errors['values']:.17g}，门槛仍1e-4。可靠完成间隔最大{timing['maximum_reliable_gap_seconds']:.6f}秒，800秒上限及240秒reserve不变。

这些GPU样例缩小了模型/GRU/batch，并使用合成静态表和观测；KL提前停止为fixture关闭。它们证明实现差异、GPU梯度和恢复接口，不是原科学PPO、完整native采样/对手历史或生产权重全量验收。真实native全载荷、完整受控路线与原定八案性能仍待完成，15%性能门槛尚无结论，不得启用或晋级。

完整新工程数据291文件、{archive['raw_bytes']}原始字节，已通过独立全量SHA核验；本地压缩包{archive['bundle_bytes']}字节，与服务器原件同时保留。旧科学模型和结果未复制、删除或改动。本地任务全工作集仍低于256MiB。

费用：本版保守CPU{CPU_seconds/3600:.6f}小时、GPU{GPU_seconds/3600:.6f}小时；含旧版CPU累计{(2741+CPU_seconds)/3600:.6f}小时。按reports/COST_LEDGER.json唯一ID追加一次，组件不要重复加账，主账本未改。全部实际作业结束，未留下自动等待、定时任务或新研究控制器。

结论、范围和每项证据见reports/ACCEPTANCE_CONCLUSION.json及ACCEPTANCE_MATRIX.json。原性能草案仍UNFROZEN_NOT_RUN；正反补丁和默认关闭配置已更新。下一步须由原唯一研究控制器按最新输入/环境/容量/共享和费用登记新的正式native/八案窗口。
'''
 (ROOT/'HANDOFF.txt').write_text(text,encoding='utf-8')
 put('DELIVERY_STATUS.json',{'status':'COMPONENT_ACCEPTANCE_PASS_FORMAL_ADOPTION_HOLD','default_enabled':False,'performance':'UNFROZEN_NOT_RUN','science_credit':0})
 files=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(ROOT.rglob('*')) if p.is_file()]
 assert sum(p.stat().st_size for p in V1.rglob('*') if p.is_file())<256*2**20
 put('DELIVERY.json',{'version':ROOT.name,'status':'COMPONENT_ACCEPTANCE_PASS_FORMAL_ADOPTION_HOLD','files':files,'inventory_excludes':'DELIVERY.json only',
  'prior_V1_sha256':sha(V1/'DELIVERY.json'),'prior_V2_sha256':sha(V2/'DELIVERY.json'),'CPU_hours':CPU_seconds/3600,'GPU_hours':GPU_seconds/3600,
  'cumulative_CPU_hours':(2741+CPU_seconds)/3600,'science_credit':0,'source_drift':drift})
 print(json.dumps({'status':'COMPONENT_ACCEPTANCE_PASS_FORMAL_ADOPTION_HOLD','files':len(files),'CPU_hours':CPU_seconds/3600,'GPU_hours':GPU_seconds/3600,
  'cumulative_CPU_hours':(2741+CPU_seconds)/3600,'cumulative_test_seconds':test_seconds,'full_probability_maxima':errors,'cold_next_step_max':maximum_cold,'working_drift':drift}))
if __name__=='__main__':main()
