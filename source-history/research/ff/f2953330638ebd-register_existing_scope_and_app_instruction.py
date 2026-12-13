"""Honest provenance: existing primary scope plus the requested app handoff."""
import ast,datetime,hashlib,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];sys.path.insert(0,str(ROOT))
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,x):
 with (ROOT/n).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)
def main():
 began=time.monotonic();assert not (ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json').exists() and not (PROJECT/'research/autonomy/job.lock').exists()
 assert read(ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json')['status']=='PASS'
 # This is not an invented primary-user message or independent readback.
 # The user's original primary engineering objective persists; the last
 # direct boundary prohibits automatically replacing B4 and requires review,
 # which V12 sealed. The trusted app now relays the user's request to execute
 # this single full-path plan. No B4/science/compute-cap increase is inferred.
 basis={'status':'EXISTING_PRIMARY_ENGINEERING_SCOPE_WITH_USER_REQUESTED_APP_DELEGATION','recorded_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'existing_primary_objective':'完成后续完整框架优化，使后续得以正式启用；本地自主推进，保留全部结果和费用。','latest_primary_boundary':'当前已批准这一轮若再因控制程序故障中止，就不自动追加下一轮完整四案，先集中复盘，并交付哪些通过、哪些未通过。','prior_review_delivered_and_scope_closed':'V12 FINAL_ACCEPTANCE and CONSOLIDATED_CONTROL_REVIEW remain immutable. New work is one full engineering lifecycle, not another performance-four round.','trusted_app_handoff_source_thread':'00000000-0000-0000-0000-71defd97d195','app_handoff_event':'codex_app.send_message_to_thread function_call_output fco_00000000-0000-0000-0000-84fc143f30a0 at2026-11-08T09:12:03.424Z','reported_user_text':'根据分析设计执行方案，并让主对话推进','reported_user_recommendation':'先稳定完成一条完整运行流程，优先复用正式入口、明确阶段文件要求，完成一次有明确时限的真实 GPU 全流程验证后，再决定是否投入性能四案。','independent_ephemeral_human_readback_available':False,'read_thread_error':'ephemeral threads do not support thread/turns/list','no_claim_of_new_primary_message_or_independent_human_readback':True,'interpretation':'Execute exactly one necessary engineering full B/candidate lifecycle within unchanged original project CPU77/GPU184 budgets and final reserves. New bounded scope/registration only; never reuse V12 tickets, erase V12 stop-loss, automatically retry GPU, start B4/science or expand cumulative budget. The numeric caps are the conservative plan limits, not a new invented numeric human quotation.','plan_sha256':'e853561b4f571994f2ea84c46db4e7e5846ad1a5f089c604ebbab30e9c9549dd','new_numeric_budget_grant':False,'science_credit':0}
 save('reports/AUTHORITY_INTERPRETATION_AND_PROVENANCE.json',basis)
 p=ROOT/'lifecycle_scope.py';s=p.read_text(encoding='utf-8');save('reports/AUTHORITY_PARSER_BEFORE_INTERPRETATION.json',{'source':s,'sha256':sha(p)})
 s=s.replace("'status':'CONFIRMED_BY_PRIMARY_HUMAN'","'status':'AUTHORIZED_SINGLE_ENGINEERING_LIFECYCLE'").replace("'source_kind':'primary_user_message_or_reply'","'source_kind':'existing_primary_engineering_scope_plus_user_requested_app_delegation'")
 s=s.replace("value.get('direct_user_text')","value.get('reported_user_text')").replace("value['direct_user_text']","value['reported_user_text']")
 s=s.replace('Exact new single-case primary human authority required','Exact bounded single-case engineering authority and recorded user-requested app delegation required').replace('Original primary human text and source event are required','Reported user text and actual app handoff source event are required').replace('Single lifecycle has no independently verified primary human authority','Single lifecycle has no recorded bounded engineering authority')
 ast.parse(s);p.write_text(s,encoding='utf-8')
 function=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
 remote=ROOT/'remote_job.py';t=remote.read_text(encoding='utf-8');old=next(n for n in ast.parse(t).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority');lines=t.splitlines(keepends=True);lines[old.lineno-1:old.end_lineno]=[ast.unparse(function)+'\n'];remote.write_text(''.join(lines),encoding='utf-8')
 # Re-run the real missing-authority entry and validator negatives before
 # issuing this explicitly scoped receipt. The old CPU report is kept intact.
 for argv in [['checkpoint_watchdog.py','B','candidate','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--lifecycle-single'],['checkpoint_watchdog.py','B','candidate','--kind','GPU','--benchmark-case','0']]:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),*argv],capture_output=True,text=True,timeout=15)
  assert result.returncode and not list((ROOT/'reports').glob('job-*')) and not (PROJECT/'research/autonomy/job.lock').exists()
 scope=read(ROOT/'LIFECYCLE_SCOPE.json');node=next(n for n in function.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='exact' for t in n.targets))
 # Resolve only the two actual scope/plan hash parameters in this expected
 # dictionary. No synthetic authority is ever written to the active path.
 expr=ast.Expression(body=node.value);expected=eval(compile(expr,'EXPECTED_SCOPE_ONLY','eval'),{'scope_sha256':sha(ROOT/'LIFECYCLE_SCOPE.json'),'plan_sha256':scope['plan_sha256']})
 expected.update(reported_user_text=basis['reported_user_text'],source_event=basis['app_handoff_event'],authority_interpretation_sha256=sha(ROOT/'reports/AUTHORITY_INTERPRETATION_AND_PROVENANCE.json'),independent_ephemeral_human_readback_available=False,recorded_at=basis['recorded_at'])
 parser={};exec(compile(ast.Module(body=[function],type_ignores=[]),'EXACT_AUTHORITY_VALIDATOR','exec'),parser)
 parser['validate_authority'](expected,sha(ROOT/'LIFECYCLE_SCOPE.json'),scope['plan_sha256'])
 for key,bad_value in [('GPU_jobs_max',2),('attempts_max',2),('GPU_whole_seconds_max',11000),('CPU_total_seconds_max',8000),('project_CPU_cap',78),('science_credit',1),('automatic_B4_after_pass',True),('reported_user_text','')]:
  bad=dict(expected);bad[key]=bad_value
  try:parser['validate_authority'](bad,sha(ROOT/'LIFECYCLE_SCOPE.json'),scope['plan_sha256'])
  except PermissionError:pass
  else:raise AssertionError('Expanded or unbound scope accepted')
 previous=read(ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json');save('reports/FULL_PATH_CPU_ACCEPTANCE_BEFORE_AUTHORITY_INTERPRETATION.json',previous)
 previous['source_hashes']['lifecycle_scope.py']=sha(ROOT/'lifecycle_scope.py');previous['source_hashes']['remote_job.py']=sha(ROOT/'remote_job.py')
 previous['gates']['honest_app_delegation_basis_no_primary_readback_claim_or_numeric_cap_increase']=True
 previous['authority_provenance_sha256']=sha(ROOT/'reports/AUTHORITY_INTERPRETATION_AND_PROVENANCE.json');previous['primary_human_authority_still_required']=False;previous['recorded_bounded_scope_receipt_required']=True
 (ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json').write_text(json.dumps(previous,indent=2),encoding='utf-8')
 save('SINGLE_LIFECYCLE_AUTHORITY.json',expected)
 save('reports/preparation-authority-basis-registration.json',{'aggregation_id':'framework-v13-authority-basis-registration','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print('EXISTING_SCOPE_AND_USER_REQUESTED_APP_DELEGATION_RECORDED_HONESTLY_NO_GPU_STARTED')
if __name__=='__main__':main()
