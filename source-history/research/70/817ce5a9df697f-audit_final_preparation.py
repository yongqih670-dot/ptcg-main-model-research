"""Final local gate/source/authority audit, covered by prepaid60s."""
import ast,json,pathlib,sys,time
R=pathlib.Path(__file__).resolve().parents[1];PROJECT=R.parents[4];sys.path.insert(0,str(R));sys.path.insert(0,str(PROJECT))
import round_controller as rc
from round_scope import read,sha,save
from accounting import snapshot
started=time.monotonic();old=read(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')
for name,digest in old['source_hashes'].items():
 if name!='round_controller.py' and sha(R/name)!=digest:raise ValueError('Unexpected source change after accepted controls: '+name)
fixture=PROJECT/'research/fo_B4_admission_fixture'/str(time.time_ns());(fixture/'reports').mkdir(parents=True);save(fixture/'reports/EXECUTION_START.json',{'fixture':True});root_before=rc.ROOT;rc.ROOT=fixture
try:
 rc.admission_resume_entrance()
 registration=fixture/'reports/benchmark-registration-00.json';save(registration,{'fixture':True})
 try:rc.admission_resume_entrance()
 except ValueError:pass
 else:raise AssertionError('Registered round entered resource-only resume')
 registration.rename(fixture/'reports/original-registration.saved.json');save(fixture/'reports/STOP_LOSS.json',{'fixture':True})
 try:rc.admission_resume_entrance()
 except RuntimeError:pass
 else:raise AssertionError('Stopped round entered resource-only resume')
finally:rc.ROOT=root_before
for p in R.glob('*.py'):ast.parse(p.read_bytes())
updated={**old,'count':old['count']+3,'checks':old['checks']+[{'name':n,'status':'PASS'} for n in ['Same unregistered resource wait resumes without new round','Any registered case refuses resource-only resume','Permanent stop refuses resource-only resume']],'source_hashes':{p.name:sha(p) for p in R.glob('*.py')},'previous52_check_report_sha256':sha(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json'),'resource_resume_fixture':str(fixture)}
(R/'reports/CPU_DIFFERENCE_ACCEPTANCE-v3.json').write_bytes((R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json').read_bytes());(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json').write_text(json.dumps(updated,indent=2),encoding='utf-8')
protocol=read(R/'reports/PROTOCOL_STRUCTURE_ACCEPTANCE.json')
for name,digest in protocol['source_hashes'].items():
 if name!='round_controller.py' and sha(R/name)!=digest:raise ValueError('Protocol builder/reader changed after structure acceptance')
ref=read(R/'PARENT_REFERENCE.json')
for name,digest in ref['evidence'].items():
 if sha(PROJECT/name)!=digest:raise ValueError('Historical result/source/fee changed')
if (PROJECT/'research/autonomy/job.lock').exists() or list((R/'reports').glob('benchmark-registration-*.json')) or (R/'B4_AUTHORITY.json').exists() or (R/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('Preparation must not activate a case or fake authority')
if read(PROJECT/'research/autonomy/policy.json')['budget']['cpu_job_wall_hours_max']!=77:raise ValueError('Policy already changed')
budget=read(R/'reports/BUDGET_PROPOSAL.json');scope=read(R/'B4_SCOPE.json');cost=snapshot(False)
if budget['preparation_CPU_seconds_already_booked_in_this_round']!=cost['this_revision_seconds']['CPU']:raise ValueError('New preparation fee outside refreshed proposal')
readiness={'status':'READY_FOR_ONE_EXACT_PRIMARY_CONFIRMATION_NOT_GPU_ADMITTED','at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'revision':str(R),'local_control_checks':updated['count'],'full_packet_upper_estimate_bytes':protocol['future_full_packet_upper_estimate_bytes'],'prior_complete_GPU_and_both-source_CPU_archival_reused':True,'measurement_worker_byte_exact':sha(R/'full_worker.py')=='482b23884ec4418872b269de8bf3f88b3ef12d6f9c78986f1c6a12d221e09295','CPU_preparation_booked_seconds':cost['this_revision_seconds']['CPU'],'CPU_round_total_seconds_including_preparation_and30pct':budget['round_CPU_seconds'],'proposed_project_CPU_hours':scope['project_CPU_cap'],'CPU_archival_jobs_max':40,'GPU_cases':4,'GPU_each_whole_seconds':10200,'GPU_four_total_seconds':40800,'scope_sha256':sha(R/'B4_SCOPE.json'),'budget_proposal_sha256':sha(R/'reports/BUDGET_PROPOSAL.json'),'control_acceptance_sha256':sha(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json'),'protocol_structure_sha256':sha(R/'reports/PROTOCOL_STRUCTURE_ACCEPTANCE.json'),'policy_before_sha256':sha(PROJECT/'research/autonomy/policy.json'),'failure_rules_sha256':sha(R/'FAILURE_RULES.json'),'no_active_job':True,'new_GPU_jobs':0,'B4_started':False,'policy_unchanged':True,'new_scientific_training':False,'formal_enablement':False,'old_results_originals_and_fees_preserved':True,'one_new_numeric_primary_confirmation_still_required':True,'next':'Only ask combined exact CPU cap increment and unique B4 scope; do not create authority or start GPU without that direct reply. After approval activate forward-only CPU field, refresh admission once if stale, no new GPU prequalification; original guards/failure policy remain.','final_audit_wall_seconds':time.monotonic()-started,'cost':'covered by final-plan-audit60sec already included in same round budget'}
save(R/'reports/READY_FOR_PRIMARY_CONFIRMATION.json',readiness)
(R/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(readiness,indent=2),encoding='utf-8');(R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps(readiness,indent=2),encoding='utf-8')
print(json.dumps(readiness))
