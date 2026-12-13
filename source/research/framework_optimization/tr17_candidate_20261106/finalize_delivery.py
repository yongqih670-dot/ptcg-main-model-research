"""Seal only this task's small artifacts. No science/model/archive traversal."""
import ast
import datetime as dt
import difflib
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[2]
ACT=PROJECT/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
START=dt.datetime.fromisoformat('2026-11-06T02:34:36+00:00')
TASK='TR17-framework-candidate-preparation-20261106'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def put(name,data):
    p=ROOT/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def ref(p):return {'path':p.relative_to(PROJECT).as_posix(),'sha256':sha(p)}

def main():
    if (ROOT/'DELIVERY.json').exists():raise SystemExit('Already sealed; create a new supplement rather than rewrite')
    audit=read(ROOT/'SOURCE_AUDIT.json');checks=read(ROOT/'reports/LOCAL_CHECKS.json')
    assert checks['status']=='PASS' and all(t['status']=='PASS' for t in checks['tests'])
    receipt=read(ROOT/checks['latest_receipt'])
    # Only syntax checks here; all executable fixtures ran under the watchdog.
    parsed=[]
    for path in ROOT.rglob('*.py'):
        if 'reports' in path.relative_to(ROOT).parts:continue
        ast.parse(path.read_text('utf-8-sig'),filename=str(path));parsed.append(path.relative_to(ROOT).as_posix())
    changes=[];forward=[];reverse=[];same=[]
    for path in sorted((ROOT/'candidate').rglob('*.py')):
        relative=path.relative_to(ROOT/'candidate').as_posix();base=ROOT/'baseline'/relative
        if base.exists() and sha(base)==sha(path):same.append(relative);continue
        before=base.read_text('utf-8-sig').splitlines(True) if base.exists() else []
        after=path.read_text('utf-8-sig').splitlines(True)
        forward+=difflib.unified_diff(before,after,fromfile='a/'+relative if base.exists() else '/dev/null',tofile='b/'+relative)
        reverse+=difflib.unified_diff(after,before,fromfile='a/'+relative,tofile='b/'+relative if base.exists() else '/dev/null')
        changes.append({'path':relative,'before_sha256':sha(base) if base.exists() else None,'after_sha256':sha(path)})
    (ROOT/'patches/forward.patch').write_text(''.join(forward),encoding='utf-8')
    (ROOT/'patches/reverse.patch').write_text(''.join(reverse),encoding='utf-8')
    put('patches/change-manifest.json',{'changes':changes,'unchanged_modules':same,'default_new_flag':False,
        'no_production_patch_applied':True,'rollback':'Rebuild the isolated baseline from the original exact hashes; preserve all candidate results and fees. Never roll science back to an older checkpoint.'})
    drift=[]
    for row in audit['files']:
        current=sha(PROJECT/row['path'])
        drift.append({'path':row['path'],'baseline_sha256':row['snapshot_sha256'],'working_sha256':current,'different':current!=row['snapshot_sha256']})
    state=read(PROJECT/'research/autonomy/state.json')
    put('reports/FINAL_SOURCE_DRIFT.json',{'observed_at':dt.datetime.now(dt.timezone.utc).isoformat(),
        'active_run_observation_only':state.get('active_run_id'),'state_updated_at':state['updated_at'],'files':drift,
        'runtime_repair_evidence':audit['repair_evidence'],'recheck_before_acceptance_required':True,
        'scope':'Minimal code hashes only. No main process/server probes or payload hashes.'})
    # Existing small timing receipts are read and attributed, never remeasured.
    timings=[]
    for run in ('20261105T021855Z_tr17-a-science-003_8d222c','20261105T132740Z_tr17-b-science-003_ddb4ab','20261105T222604Z_tr17-b-science-004_87dc1a'):
        p=PROJECT/'runs'/run/'remote-results/phase-timing-train.json';d=read(p)
        timings.append({'evidence':ref(p),'wall_seconds':d['wall_seconds'],'exclusive_seconds':d['exclusive_seconds'],
            'exclusive_fraction':{k:v/d['wall_seconds'] for k,v in d['exclusive_seconds'].items()},
            'metadata':d['metadata'],'inclusive_spans_not_added':True,'cross_process_not_added':True})
    put('reports/HOTSPOT_AUDIT.json',{'observations':timings,
        'mapping_specific_seconds':None,'CPU_reference_core_specific_seconds':None,'CPU_GPU_transfer_specific_seconds':None,
        'hypothesis':'Repeated raw-option index dictionary construction can be reused by complete content identity, while executing the same current scalar gather/stack.',
        'not_a_claim_of_bottleneck_or_speedup':True,
        'deferred':[{'area':'storage capacity scans and control residual','reason':'Larger observed host spans, but shared-capacity freshness and accepted cache/control boundaries must not be weakened. Residual is not a separately profiled CPU function.'},
                    {'area':'sequence grouping','reason':'Accepted transaction already stores complete game_groups; no redundant new grouping cache added.'},
                    {'area':'outbox/transport','reason':'Existing bounded reuse/reconnect and independently full-hash ACK checks retained byte-for-byte.'}],
        'performance_risk':'Mapping cost is an unknown subset of PPO; this minimal candidate may fail the 15% whole-job gate.',
        'historical_v3_29_09_percent':'Historical Windows scope only; no new TR17 performance result.'})
    env=PROJECT/'runs'/audit['run']/'environment.json'
    manifest=PROJECT/'runs'/audit['run']/'remote-training-manifest.json';rm=read(manifest)
    put('reports/INTERFACE_AND_ENVIRONMENT.json',{'baseline_runtime':audit['runtime'],'actual_run_manifest':ref(manifest),
        'observed_environment_file':ref(env),'environment_warning':'The run environment.json is an inherited Windows GPU smoke record dated 2026-10-23; not a fresh Linux server environment certificate.',
        'server_environment':'REQUIRES_FRESH_CONTROLLER_BINDING_BEFORE_ACCEPTANCE',
        'local_test_environment':receipt['environment'],'module_import_proof':ref(ROOT/checks['latest_receipt'].replace('receipt.json','imports.json')),
        'A':'Original nonrecurrent forward_eval/evaluate_decisions/PPO, same tensor arithmetic and batch membership.',
        'B':'zone-gru-v2 forward_step; whole-game BPTT; canonical differentiable FP32 CPU trunk and original CUDA extensions/Adam unchanged.',
        'new_flag':{'framework_candidate_action_map_cache':False},'baseline_existing_switches':rm['framework_v3_optimizations'],
        'transport_spec':rm.get('TR17_transport_reconnect'),'transport_binding':'Exact accepted runtime + actual run source manifest; only local stubs newly tested, no new SSH certificate.',
        'derived_cache':'At most 256 entries / 1 MiB conservatively charged entries plus fixed schema/container overhead; never serialized. Model/device/precision changes reject and clear; mapping bytes invalidate entries.',
        'sampling':'Original choose_decision path unchanged; only replay evaluation uses the new cache.',
        'checkpoint_schema':'Unchanged; reconstruct an empty enabled cache on each cold candidate instance after model device/dtype setup.'})
    matrix=[
        ('A/B replay arithmetic','PASS_LOCAL_SYNTHETIC','Exact outputs, gradients, two Adam steps; tiny trunk with actual B zone/GRU and original replay functions.'),
        ('Action/sequence coverage','PASS_LOCAL_SYNTHETIC','Overflow STOP, multiselect, masks, missing/duplicate/order/version rejection, content invalidation and cache bounds.'),
        ('Full BPTT and hidden isolation','PASS_LOCAL_SYNTHETIC','Gradient reaches first recurrent state and trunk; forced actions do not advance hidden; separate player/game tracker.'),
        ('Two cold points/partial PPO/all CPU RNG','PASS_LOCAL_SYNTHETIC','Exact model/optimizer/Python/NumPy/Torch/independent CPU sampler; pending, league and cursor; first-epoch coverage exactly once.'),
        ('Durability/ACK/transport/clock faults','PASS_LOCAL_SYNTHETIC','Prepublication and replace failures, missing/replayed/foreign ACK, identity replacement, backpressure, disconnect, bounded retries, stale clock and writer stall.'),
        ('Finite runner gates','PASS_LOCAL_SYNTHETIC','Default plan; missing role/closure/ticket/budget/resource/adapter/order references reject. Synthetic admitted request never executes.'),
        ('Source repair preservation','PASS_BYTE_COMPARISON','All reference core/FP32/reserve/clock/outbox/transport/transaction modules unchanged; only core optional gather dispatch, train opt-in and new cache differ.'),
        ('Real inherited Transformer/native input','NOT_RUN','No original model or scientific checkpoint loaded; future both-arm real-input engineering acceptance required.'),
        ('Actual CUDA and complete parity','NOT_RUN','Full actual payloads; probability/selected logp/value <=1e-4 unchanged.'),
        ('Actual CUDA cold next step','NOT_RUN','Two independent cold points, all CUDA RNG/state, partial PPO; <=5e-6 against uninterrupted repeat, no bitwise CUDA claim.'),
        ('Linux service/real transport/resource guards','NOT_RUN','Actual identity/sharing/hard stop/capacity/ACK loss/reconnect; reliable completed-to-completed <=800 s, reserve>=240 s plus adaptive high water.'),
        ('Eight-case same-input performance','UNFROZEN_NOT_RUN','4 A + 4 B, baseline/candidate/candidate/baseline; full-job metric and resource gates.'),
        ('Production integration','NOT_AUTHORIZED_NOW','TR17 A+B+9750 BO3 sealing and new sole-controller finite registration/accepted adapter required.')]
    put('reports/ACCEPTANCE_MATRIX.json',{'items':[{'item':a,'status':b,'scope':c} for a,b,c in matrix],
        'local_receipt':checks['latest_receipt'],'local_checks_are_not_native_or_GPU_acceptance':True})
    # Costs below are historical anchors, not a forecast falsely signed as a ticket.
    cost_case=ACT/'case-execution/tr17-b-v110-reference-cut-001.json';measured=read(cost_case)['charged_seconds']
    catalog=PROJECT/'runs/20261105T132405Z_tr17-b-v110-reference-archive-001_1876d0/verified-archive-catalog.json'
    objects=read(catalog)['objects'];raw_bytes=sum(x['ack']['bytes'] for x in objects)
    order=[{'arm':a,'variant':v,'case':i+1} for a in ('A','B') for i,v in enumerate(('baseline','candidate','candidate','baseline'))]
    put('PERFORMANCE_PROTOCOL_DRAFT.json',{'status':'UNFROZEN_NOT_RUN','order':order,'new_science_credit':0,
        'inputs':{'A':None,'B':None,'native_seeds':None,'environment':None,'hardware':None,'fixed_workload':None,
            'required':'Actual TR17 complete BO3, long sequences including >minibatch games, nonempty partial PPO and real-size archive references; exact identities/counts frozen before any candidate timing. Old 48 BO3 is insufficient as an assumed coverage certificate.'},
        'same_input_rules':['Each arm compared to its own accepted baseline, never A strength versus B strength.',
            'Same seeds, sampling order, opponents, FP32, batch/game boundaries, RNG, PPO formula and effective first-epoch accounting.',
            'Candidate single new flag true; baseline false; same already-enabled v3 flags and canonical CPU reference core.',
            'No sequence truncation, hidden/gradient caching, AMP or parallel sampling; zero science credit; never adopt engineering checkpoints.'],
        'primary_metric':'Monotonic end-to-end preparation + exact fixed workload + reliable saves/full hash ACK + independent two-point cold recovery + lossless full retention.',
        'timing':'Same accepted phase_timing.py and wrapper instrumentation in both variants; exclusive main spans, nested inclusive spans separately nonadditive; separately calibrate/report instrumentation overhead. CPU/GPU kernel attribution unavailable unless separately bounded.',
        'waits':'Report original wall, evidenced shared waits and net execution separately. Unknown time charged. No selective deletion of slow/failed/conflicted cases; fixed order retained.',
        'gates':{'B_median_reduction_min':.15,'A_median_regression_max':.05,'RSS_median_max':'baseline * 1.10 + 128 MiB',
            'cold_median_max':'baseline * 1.10 + 5 seconds','retained_bytes_median_max':'baseline * 1.05 + 1 MiB',
            'parity_max':1e-4,'CUDA_next_step_max':5e-6,'reliable_completed_gap_seconds_max':800,'checkpoint_reserve_min_seconds':240,
            'adaptive_high_water_reserve':True,'all_correctness_and_coverage_must_pass':True},
        'results':None,'statistical_claim':'Small repeats are descriptive; no significance claim or extra samples to pass.',
        'cost_estimate':{'status':'INDICATIVE_UNBOUND_NOT_A_TICKET_OR_BUDGET_RESERVATION','safety_factor':1.30,
            'historical_B_unit':{'evidence':ref(cost_case),'charged_GPU_seconds':measured,'unit':'8335 pending decisions full parity, disposable partial cut and original cold evidence; not a whole-PPO performance case',
                'with_30_percent_seconds':measured*1.3},
            'historical_payload_catalog':{'reference':ref(catalog),'objects':len(objects),'raw_bytes':raw_bytes,'bytes_read_this_task':catalog.stat().st_size,'full_payload_not_read':True},
            'future_GPU_formula':'1.30 * sum(measured same-device prepare + native fixed BO3 sampling + exact complete PPO steps + both cold points per A/B case). Do not scale B parity-only cost into a full PPO certificate.',
            'future_CPU_formula':'1.30 * (measured prepare + full independent hash/decompress/ACK/retention bytes at measured rate + both cold audits + all failures/support).',
            'future_storage_formula':'All original retained bundles + 8 new complete cases + at least 2 recovery points/case; 20 GiB free and then-effective hard caps.',
            'A_total_CPU_GPU_hours':None,'B_total_CPU_GPU_hours':None,'reason_unbound':'Input sizes/counts, future Linux hardware and complete-work component costs not yet frozen. Sole controller must measure admitted preparation and compute actual bounded request with +30%; no automatic increase.'}})
    put('DEFAULT_CONFIG.json',{'framework_candidate_action_map_cache':False,'engineering_only':True,'new_science_credit':0})
    put('benchmarks/REQUEST_TEMPLATE.json',{'schema':1,'scope':'TR17-framework-candidate-acceptance-20261106',
        'mode':'isolated_engineering','science_credit':0,'controller_thread_id':'00000000-0000-0000-0000-eae5e339ca7f',
        'run_id':None,'TR17_closure':None,'freeze':None,'registration':None,'ticket':None,'budget':None,
        'resources':None,'drift_recheck':None,'adapter_registration':None,'case':None,'output_root':None,
        'note':'Intentionally incomplete and rejected. Never fill with old TR17 science tickets.'})
    put('reports/STATIC_CHECKS.json',{'status':'PASS','parsed_files':parsed,'candidate_differences':changes,
        'unchanged_module_count':len(same),'all_source_modules_from_bound_run':True,'real_payloads_loaded':0})
    # Preserve every attempt receipt; charge one conservative wall envelope,
    # with embedded test time subtracted from preparation to avoid double count.
    records=[]
    for p in sorted((ROOT/'reports').glob('local-*/receipt.json')):
        r=read(p);records.append({'aggregation_id':r['aggregation_id'],'receipt':ref(p),'status':r['status'],
            'CPU_job_seconds':r['worker_wall_seconds'],'GPU_job_seconds':0,'failure':r.get('failure'),'included_in_task_total':True})
    observed=(dt.datetime.now(dt.timezone.utc)-START).total_seconds();billed=math.ceil((observed+60)/60)*60
    tests=sum(r['CPU_job_seconds'] for r in records)
    put('reports/COST_LEDGER.json',{'aggregation_id':TASK+'-01a181eb','status':'SEALED_LOCAL_PENDING_SINGLE_CONTROLLER_AGGREGATION',
        'start_UTC':START.isoformat(),'observed_until_UTC':dt.datetime.now(dt.timezone.utc).isoformat(),
        'preparation_and_all_check_observed_wall_seconds':observed,'conservative_billed_CPU_seconds':billed,'conservative_billed_CPU_hours':billed/3600,
        'rounding_rule':'Charge whole task wall including reasoning/preparation; round up and add <=120s explicit closeout allowance. Observed time and charged time remain distinct.',
        'test_job_seconds':tests,'preparation_including_closeout_billed_seconds':billed-tests,
        'GPU_seconds':0,'science_credit':0,'wait_exemption_seconds':0,'records':records,
        'aggregation_rule':'Aggregate this task total ONCE by aggregation_id. Per-attempt rows are included components, not additional charges. Old ledgers unchanged.',
        'ordinary_CPU_margin_after_reserving_entire_main_TR17_CPU_and_final_reserve_at_admission_seconds':receipt['admission']['available_after_main_and_final_reserves_seconds'],
        'new_raw_tickets_issued':0,'global_ledger_modified':False})
    handoff=f'''候选交付：READY_FOR_ACCEPTANCE（有条件），尚未验收、未启用。

任务目录：{ROOT}
生产基线：{audit['run']} 的真实 source 快照；运行时 49b6916e84481e9283693598b4028ffd015a3be2a2c509cdd9ff0de16d53bc69。
仅新增 framework_candidate_action_map_cache，默认 false。缓存完整 mapping 字节所确定的整数 gather 位置；不缓存 logits、mask、hidden、参数或梯度。一个缓存最多 256 项/1 MiB 条目预算，schema/设备/精度改变即拒绝并清空，输入字节改变重新构造。
原数学、B 可微 CPU 参考主干、完整小局 BPTT、partial PPO、800 秒可靠完成间隔、至少 240 秒自适应 reserve、live-clock、durable writer、outbox、重连和 ACK 原字节保留。

本地结果：{len(checks['tests'])} 项轻量检查通过。两点恢复是小型 CPU fixture；完整 Transformer、native、CUDA、完整科学载荷、服务器传输和同量性能均未执行。
实际轻量测试使用项目 .venv 依赖，由同版本 pythonw.exe -I -S 启动一个受 Job Object/进程树/RSS/时间/单核守护的 worker；无额外控制台进程。失败和原始输出全部留在 reports/local-*。

可复现命令（工作目录 D:/project）：
  .\\.venv\\Scripts\\python.exe -B research/framework_optimization/tr17_candidate_20261106/benchmarks/local_checks.py
  上述默认只显示计划；加 --run 才进行有限合成检查，仍须通过实时资源和普通预算准入。
  .\\.venv\\Scripts\\python.exe -B research/framework_optimization/tr17_candidate_20261106/patches/overlay.py
  默认仅核对补丁字节，不改生产文件。
  .\\.venv\\Scripts\\python.exe -B research/framework_optimization/tr17_candidate_20261106/benchmarks/acceptance_runner.py
  默认仅输出未冻结八案计划。

未来唯一研究控制器的接入顺序：
1. TR17 两臂和原冻结 9750 BO3 全部封存后，重核最新已验收运行时/修复/环境/硬件与本候选漂移；有漂移先重新对接和差异验收，不自动复用失配证书。
2. 在新隔离受控 source 树使用补丁；SOURCE_AUDIT 的每个旧哈希必须严格匹配。开关 false 为基线，true 为候选。工程 checkpoint 永不成为科学起点。采样与评测运行时本轮不切换。
3. 冻结真实 A/B 完整 BO3、长序列、partial PPO、归档目录和全载荷；先做 native/CUDA/完整 parity、两点冷恢复和下一步差异，既定 1e-4/5e-6 保持。
4. 原控制器登记新票据/普通预算/身份/资源，并提供已验收的 controlled adapter。它调用已有受控入口，实际执行硬停止、进程树、共享、容量、完整哈希 ACK 和独立结果验证。此准备包没有签发 adapter 接入证书，不另建科学驱动。
5. REQUEST_TEMPLATE 所有 null 都是硬阻塞；runner 仅在原控制器身份、完整闭环封存、新冻结/票据/预算/资源/adapter 哈希均一致时放行。--execute 必须由控制器显式调用。正式未来命令模板：
   <PROJECT_PYTHON> -B benchmarks/acceptance_runner.py --role sole_research_controller --request <NEW_REGISTERED_REQUEST> --execute
   服务器使用原受控服务入口及其冻结 Linux Python/原4CPU/48GiB与GPU共享份额；不可直接在服务器裸跑此候选。
6. 每臂按 baseline/candidate/candidate/baseline 串行，共八案，完整端到端中位数 B 减少至少15%、A退化不超过5%，并通过协议所有资源/恢复/覆盖门槛。未过或未测都不启用。

回退：开关 false 恢复原 gather 路径；完整撤销用 reverse.patch 在新的隔离树恢复相同基线字节，或重建 baseline。恢复只能使用同一最新完整科学状态，不倒退权重，不删除候选结果和费用。
费用：本任务保守计费 {billed/3600:.6f} CPU 作业小时、GPU 0、科学增量0。主账本未改；由唯一研究控制器按 COST_LEDGER aggregation_id 聚合一次。
性能：UNFROZEN_NOT_RUN；历史29.09%不作本轮收益。动作映射尚未独立计时，可能达不到15%；控制/容量大项留待证据充分的后续方案。
任务结束后不留下 worker、轮询、定时器或自动切换。
'''
    (ROOT/'HANDOFF.txt').write_text(handoff,encoding='utf-8')
    put('READY_FOR_ACCEPTANCE.json',{'task_id':TASK,'status':'READY_FOR_ACCEPTANCE','conditional':True,
        'meaning':'Isolated candidate/source patches/local fixtures and fail-closed finite handoff are prepared. Not acceptance, not performance success, not production enablement.',
        'local_checks':ref(ROOT/'reports/LOCAL_CHECKS.json'),'acceptance_matrix':ref(ROOT/'reports/ACCEPTANCE_MATRIX.json'),
        'default_enabled':False,'production_files_changed':False,'science_credit':0,'server_jobs_started':0,
        'pending':['TR17 both arms + frozen 9750 BO3 sealed','latest source/environment drift recheck','frozen real inputs and eight-case protocol',
                   'new sole-controller ticket/budget/resource and accepted controlled adapter','actual native/CUDA/full load/2 cold/partial/transport acceptance','same-input full-job performance gates'],
        'performance_status':'UNFROZEN_NOT_RUN','no_background_worker_retained':True})
    files=[]
    for path in sorted(ROOT.rglob('*')):
        if path.is_file():files.append({'path':path.relative_to(ROOT).as_posix(),'bytes':path.stat().st_size,'sha256':sha(path)})
    put('DELIVERY.json',{'task_id':TASK,'status':'READY_FOR_ACCEPTANCE_CONDITIONAL','files':files,
        'inventory_excludes':'DELIVERY.json itself only','total_artifact_bytes_before_inventory':sum(f['bytes'] for f in files),
        'all_original_failures_retained':True,'no_large_payload_read_or_copied':True,'actual_source_files_per_variant':len(audit['files']),
        'current_working_source_drift':[r['path'] for r in drift if r['different']],
        'local_fixture_count':len(checks['tests']),'CPU_billed_hours':billed/3600,'GPU_hours':0,'scientific_credit':0})
    print(json.dumps({'status':'READY_FOR_ACCEPTANCE_CONDITIONAL','files':len(files),'bytes':sum(f['bytes'] for f in files),
        'local_checks':len(checks['tests']),'CPU_billed_hours':billed/3600,'drift':[r['path'] for r in drift if r['different']]}))

if __name__=='__main__':main()
