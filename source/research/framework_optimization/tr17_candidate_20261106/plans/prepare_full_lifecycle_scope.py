"""Prepare one full-worker scope without inheriting any closed GPU ticket."""
import ast,datetime,hashlib,json,pathlib,time
PROJECT=pathlib.Path(__file__).resolve().parents[4]
BASE=PROJECT/'research/framework_optimization/tr17_candidate_20261106'
OLD=BASE/'revisions/v12_20261108_reviewed_B4_after_exit_repair'
ROOT=BASE/'revisions/v13_20261108_full_B_lifecycle'
PLAN=BASE/'plans/CONTROL_CHAIN_STABILITY_EXECUTION_PLAN_20261108.json'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 began=time.monotonic();assert sha(PLAN)=='e853561b4f571994f2ea84c46db4e7e5846ad1a5f089c604ebbab30e9c9549dd'
 assert not (PROJECT/'research/autonomy/job.lock').exists();plan=read(PLAN)
 for name,h in plan['evidence_sha256'].items():assert sha(OLD/name)==h
 assert read(OLD/'FINAL_ACCEPTANCE.json')['no_active_job'] and (OLD/'reports/STOP_LOSS.json').exists()
 ROOT.mkdir();(ROOT/'reports').mkdir();(ROOT/'reports/reused').mkdir()
 for p in OLD.rglob('*.py'):
  rel=p.relative_to(OLD)
  if any(x in rel.parts for x in ['reports','__pycache__']) or rel.as_posix() in ['control_preaccept_worker.py','execution_boundaries.py']:continue
  target=ROOT/rel;target.parent.mkdir(parents=True,exist_ok=True);data=p.read_bytes()
  if len(rel.parts)==1:data=data.replace(b'framework-v12-',b'framework-v13-').replace(b'PTCG_V12_',b'PTCG_V13_')
  target.write_bytes(data)
 for name in ['INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']:(ROOT/name).write_bytes((OLD/name).read_bytes())
 # Discard the unused preview dispatch by selecting the exact already CPU-
 # accepted watchdog; the original FULL worker and all math remain exact.
 (ROOT/'checkpoint_watchdog.py').write_bytes((OLD.parent/'v11_20261108_process_exit_repair/checkpoint_watchdog.py').read_bytes())
 assert sha(ROOT/'full_worker.py')==plan['evidence_sha256']['full_worker.py']
 for p in (OLD/'reports/reused').glob('*.json'):(ROOT/'reports/reused'/p.name).write_bytes(p.read_bytes())
 for name in ['FINAL_ACCEPTANCE.json','reports/FINAL_ARCHIVE.json','reports/FINAL_COST_LEDGER.json','reports/CONSOLIDATED_CONTROL_REVIEW.json','reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json']:
  (ROOT/'reports/reused'/('V12_'+pathlib.Path(name).name)).write_bytes((OLD/name).read_bytes())
 ref=read(OLD/'PARENT_REFERENCE.json');ref['latest_closed_revision']={'path':OLD.relative_to(PROJECT).as_posix(),'sources':{n:sha(OLD/n) for n in ['FINAL_ACCEPTANCE.json','reports/FINAL_ARCHIVE.json','reports/FINAL_COST_LEDGER.json','reports/STOP_LOSS.json','PARENT_REFERENCE.json']},'cumulative_pending_hours':read(OLD/'FINAL_ACCEPTANCE.json')['cumulative_pending_hours']}
 ref['scientific_budget_used_at_parent_seal']=read(PROJECT/'research/autonomy/state.json')['budget_used']
 (ROOT/'PARENT_REFERENCE.json').write_text(json.dumps(ref,indent=2),encoding='utf-8')
 scope={'schema':1,'scope':'framework-v13-one-full-B-candidate-lifecycle','project_id':'00000000-0000-0000-0000-4000ec5b6d9f','plan_sha256':sha(PLAN),'GPU_jobs_max':1,'attempts_max':1,'arm':'B','variant':'candidate','worker':'checkpoint_watchdog.py','actual_full_worker':'full_worker.py','full_worker_sha256':sha(ROOT/'full_worker.py'),'GPU_whole_seconds_max':10200,'GPU_runtime_seconds':9960,'startup_terminal_reserve_seconds':240,'CPU_total_seconds_max':7200,'CPU_prelaunch_seconds_max':3600,'CPU_closure_seconds_reserved':3600,'CPU_job_whole_seconds_max':1800,'CPU_controlled_jobs_max':4,'project_CPU_cap':77,'project_GPU_cap':184,'closed_V12_CPU78_exception_not_carried_forward':True,'final_reserves':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},'local_hard_GiB':240,'server_hard_GiB':256,'warning_GiB':200,'physical_free_GiB':20,'RAM_start_GiB':11,'RAM_runtime_reserve_GiB':8,'GPU':{'index':4,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e','name':'NVIDIA GeForce RTX 4090 D','driver':'615.71.09','total_MiB':49140},'CPU_cores':4,'cgroup_RAM_GiB':32,'torch_threads':2,'AMP':False,'reliable_full_ACK_max_seconds':800,'telemetry_age_max_seconds':5,'telemetry_coverage_min':.99,'own_GPU_MiB_max':10240,'parity_error_max':1e-4,'next_step_error_max':5e-6,'science_credit':0,'performance_sample':False,'engineering_output_as_scientific_parent':False,'automatic_GPU_retry':False,'automatic_replacement_round':False,'automatic_B4_after_pass':False,'all_old_failures_results_fees_retained':True,'parent_sealed_stop_loss_sha256':sha(OLD/'reports/STOP_LOSS.json')}
 (ROOT/'LIFECYCLE_SCOPE.json').write_text(json.dumps(scope,indent=2),encoding='utf-8')
 (ROOT/'reports/AUTHORIZATION_PROVENANCE_STATUS.json').write_text(json.dumps({'status':'SIDE_INSTRUCTION_REPORTED_PRIMARY_READBACK_NOT_AVAILABLE','source_thread':'00000000-0000-0000-0000-71defd97d195','reported_human_instruction':plan['authority']['human_instruction_verbatim'],'reported_recommendation':plan['authority']['referenced_recommendation'],'read_thread_error':'ephemeral threads do not support thread/turns/list','targeted_local_session_check':'No source ephemeral session file and no literal matching human user message in primary session; delegated assistant quote is retained as reported context.','plan_and_all9_evidence_hashes_verified':True,'GPU_authority_file_created':False,'GPU_ticket_may_be_issued':False,'CPU_preparation_only':True},indent=2,ensure_ascii=False),encoding='utf-8')
 (ROOT/'reports/preparation-bootstrap.json').write_text(json.dumps({'aggregation_id':'framework-v13-source-bootstrap','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},indent=2),encoding='utf-8')
 print(json.dumps({'status':'SINGLE_FULL_WORKER_SCOPE_PREPARED_NO_GPU_AUTHORITY','root':str(ROOT),'full_worker_byte_exact':True,'old_stop_loss_preserved':True}))
if __name__=='__main__':main()
