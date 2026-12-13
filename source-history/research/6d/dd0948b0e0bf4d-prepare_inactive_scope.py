"""Reviewable fresh B4 source/limits; missing direct authority blocks GPU."""
import ast,datetime,hashlib,json,pathlib,time
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
V10=ROOT.parent/'v10_20261108_GPU4_B4_tail_repair';V11=ROOT.parent/'v11_20261108_process_exit_repair'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(n,x):
 p=ROOT/n;p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)
def change(n,pairs):
 p=ROOT/n;s=p.read_text(encoding='utf-8')
 for a,b in pairs:
  assert a in s,(n,a[:60]);s=s.replace(a,b)
 ast.parse(s);p.write_text(s,encoding='utf-8')
def validator(n,name,var,value):
 p=ROOT/n;s=p.read_text(encoding='utf-8');node=next(x for x in ast.parse(s).body if isinstance(x,ast.FunctionDef) and x.name==name)
 assign=next(x for x in node.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==var for t in x.targets));assign.value=ast.parse(repr(value),mode='eval').body
 lines=s.splitlines(keepends=True);lines[node.lineno-1:node.end_lineno]=[ast.unparse(node)+'\n'];p.write_text(''.join(lines),encoding='utf-8')
def main():
 began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
 assert read(V11/'FINAL_ACCEPTANCE.json')['all_originals_retained_both_sides']
 # Use the runnable engineering driver, plus only the genuinely CPU-accepted
 # process-exit repairs. Copy implementation trees as exact bytes.
 for path in V10.rglob('*.py'):
  rel=path.relative_to(V10)
  if any(x in rel.parts for x in ['reports','__pycache__']):continue
  target=ROOT/rel;target.parent.mkdir(parents=True,exist_ok=True);data=path.read_bytes()
  if len(rel.parts)==1:data=data.replace(b'framework-v10-',b'framework-v12-').replace(b'PTCG_V10_READONLY_AUTHENTICATED_READY',b'PTCG_V12_READONLY_AUTHENTICATED_READY')
  target.write_bytes(data)
 for n in ['checkpoint_watchdog.py','full_worker.py','idle_gpu_sensor.py','process_exit_guard.py']:(ROOT/n).write_bytes((V11/n).read_bytes())
 for n in ['INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','APPROVED_SCOPE_DRAFT.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']:(ROOT/n).write_bytes((V10/n).read_bytes())
 for p in (V10/'reports/reused').glob('*.json'):
  target=ROOT/'reports/reused'/p.name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
 for source,dest in [(V11/'reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json','V11_ACTUAL_PROCESS_EXIT_REPAIR.json'),(V11/'FINAL_ACCEPTANCE.json','V11_FINAL_ACCEPTANCE.json'),(V10/'reports/ACTUAL_SCOPED_CAPACITY_ACCEPTANCE.json','V10_ACTUAL_CAPACITY.json'),(V10/'reports/ACTUAL_WRONG_MANIFEST_FENCE_REJECTION.json','V10_WRONG_MANIFEST.json'),(V10/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json','V10_CONTROL_ACCEPTANCE.json')]:
  (ROOT/'reports/reused'/dest).write_bytes(source.read_bytes())
 parent=read(V10/'PARENT_REFERENCE.json');parent['previous_latest_closed_revision']=parent['latest_closed_revision']
 parent['latest_closed_revision']={'path':V11.relative_to(PROJECT).as_posix(),'sources':{n:sha(V11/n) for n in ['FINAL_ACCEPTANCE.json','reports/FINAL_COST_LEDGER.json','reports/FINAL_ARCHIVE.json','reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json','PARENT_REFERENCE.json']},'cumulative_pending_hours':read(V11/'FINAL_ACCEPTANCE.json')['cumulative_pending_hours']}
 parent['V10_and_V11_CPU_hours_already_charged']=read(V10/'FINAL_ACCEPTANCE.json')['this_revision_hours']['CPU']+read(V11/'FINAL_ACCEPTANCE.json')['this_revision_hours']['CPU']
 parent['V10_failed_GPU_seconds']=read(V10/'FINAL_ACCEPTANCE.json')['original_GPU_case_seconds']
 put('PARENT_REFERENCE.json',parent)
 measured_archive=read(V10.parent/'v4_20261107/reports/job-framework-v4-20261107T060910Z-322d9bb686/receipt.json')['charged_seconds']
 cpu_forecast=1.3*4*(measured_archive+300)+4*335+4*120+1500+600
 assert cpu_forecast<11700 and 16200-parent['V10_and_V11_CPU_hours_already_charged']*3600>11700
 shared=read(V10/'GPU_SHARED_PROPOSAL.json')
 shared.update(status='DRAFT_NO_NEW_DIRECT_GPU_AUTHORITY',scope='v12-GPU4-idle-complete-B4-after-actual-process-exit-repair',new_round_CPU_seconds_max=11700,original_V10_V11_V12_cumulative_CPU_seconds_max=16200,failed_v10_GPU_seconds=parent['V10_failed_GPU_seconds'],failed_v10_plus_new_GPU_seconds_max=parent['V10_failed_GPU_seconds']+40800,old_results_failures_and_original_fees_retained=True,CPU_process_exit_acceptance_sha256=sha(V11/'reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json'))
 put('GPU_SHARED_PROPOSAL.json',shared)
 required={k:v for k,v in read(V10/'FORWARD_BENCHMARK_AUTHORITY.json').items() if k not in ['source_kind','question_item_id','direct_user_question','direct_user_reply','recorded_at','parent_authority_sha256']}
 required.update(scope='framework-v12-reuse-A4-new-complete-B4-after-process-exit-repair',revision=ROOT.name,new_round_CPU_seconds_max=11700,original_V10_V11_V12_cumulative_CPU_seconds_max=16200,old_failed_V10_protocol_sha256=sha(V10/'PERFORMANCE_PROTOCOL.json'),CPU_process_exit_acceptance_sha256=sha(V11/'reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json'))
 required.pop('approved_draft_sha256',None)
 put('FORWARD_BENCHMARK_AUTHORITY_DRAFT.json',{**required,'status':'DRAFT_REQUIRES_FRESH_PRIMARY_USER_CONFIRMATION','parent_authority_sha256':sha(ROOT/'AUTHORITY.json'),'CPU_forecast_seconds':cpu_forecast,'GPU_authority':False,'why':'V10 froze no replacement and its first case failed in the RSS monitor; no optimizer updates were admitted. Fresh exactly4 cases are a new scope; original failure and fees remain.'})
 required['approved_draft_sha256']=sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY_DRAFT.json')
 exact={'schema':1,'status':'DIRECT_USER_CONFIRMED','scope':shared['scope'],'source_kind':'primary_user_reply','proposal_sha256':sha(ROOT/'GPU_SHARED_PROPOSAL.json'),'new_B_cases':4,'whole_case_seconds':10200,'new_GPU_seconds_max':40800,'new_scientific_training':False,'all_old_results_originals_and_fees_retained':True}
 for n in ['ticket_scope.py','remote_job.py']:validator(n,'validate_authority','required',required)
 for n in ['shared_gpu_policy.py','remote_job.py']:validator(n,'validate_authorization','exact',exact)
 change('ticket_scope.py',[("root.name!='v10_20261108_GPU4_B4_tail_repair'",f"root.name!={ROOT.name!r}")])
 change('remote_job.py',[("if P['CPU_whole_deadline_unix']!=P['CPU_whole_started_unix']+1800 or not 0<P['maximum_seconds']<=1800 or time.time()+P['maximum_seconds']>P['CPU_whole_deadline_unix']:raise ValueError('CPU whole-job1800s bound differs')", "if P['CPU_whole_deadline_unix']!=P['CPU_whole_started_unix']+1800 or not 0<P['maximum_seconds']<=1800:raise ValueError('CPU whole-job1800s bound differs')\n P['maximum_seconds']=min(P['maximum_seconds'],int(P['CPU_whole_deadline_unix']-time.time()-30))\n if P['maximum_seconds']<60:raise TimeoutError('Actual source delivery left insufficient original CPU whole-job time')")])
 change('performance.py',[("remaining['CPU']<3.75",f"remaining['CPU']<{cpu_forecast!r}/3600")])
 change('final_report.py',[("cumulative_unaggregated_prior_and_v10_hours","cumulative_unaggregated_prior_and_v12_hours")])
 change('finalize_archives.py',[("Every original V10 CPU/measurement/archival server case; sealed V4/V5/V6/V7/V8/V9 originals", "Every original V12 CPU/measurement/archival server case; sealed V10/V11 and all earlier originals")])
 put('reports/INACTIVE_FRESH_SCOPE_PREPARATION.json',{'status':'NEW_SCOPE_SOURCES_PREPARED_GPU_NOT_AUTHORIZED','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'new_GPU_jobs':0,'new_B_cases_requested':4,'new_GPU_seconds_requested':40800,'failed_V10_GPU_seconds_preserved':parent['V10_failed_GPU_seconds'],'latest_failed_plus_new_GPU_seconds_max':parent['V10_failed_GPU_seconds']+40800,'prospective_new_CPU_seconds_max':11700,'original_cumulative_CPU_seconds_max_unchanged':16200,'old_V10_V11_CPU_hours':parent['V10_and_V11_CPU_hours_already_charged'],'complete_CPU_forecast_seconds':cpu_forecast,'forecast_basis':{'actual_original_complete_full_B_archive_CPU_seconds':measured_archive,'additional_XML_bytes_copy_transfer_allowance_per_case_seconds':300,'four_sources':4,'margin':1.3,'readiness4x335_seconds':1340,'capacity4x120_seconds':480,'terminal_reconstruction_package_allowance_seconds':1500,'preparation_allowance_seconds':600},'server_hard_GiB':256,'local_hard_GiB':240,'project_CPU_cap_hours':78,'all_scientific_and_performance_gates_unchanged':True,'fresh_primary_reply_required':True,'source_input_originals_preserved':True,'science_credit':0})
 put('reports/preparation-source-bootstrap.json',{'aggregation_id':'framework-v12-inactive-source-bootstrap','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':'INACTIVE_DRAFT_PREPARED','CPU_forecast_seconds':cpu_forecast,'new_GPU_authority':False,'old_CPU_limit_not_extended':True}))
if __name__=='__main__':main()
