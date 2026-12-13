"""Only changed support/supervision/activation paths; reuse prior41 checks."""
import copy,json,pathlib,subprocess,sys,time,types
import psutil
R=pathlib.Path(__file__).resolve().parents[1];PROJECT=R.parents[4];sys.path.insert(0,str(R));sys.path.insert(0,str(PROJECT))
import round_scope as rs,round_controller as rc,timeout_support as ts
from gpu_supervisor import launch
from activate_budget import proposed_policy

def main():
 begin=time.monotonic();old=rs.read(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json');checks=[];base=PROJECT/'research/fo_B4_final_fixtures'/str(time.time_ns());base.mkdir(parents=True)
 allowed={'round_controller.py','accounting.py','planning.py','activate_budget.py','gpu_supervisor.py','timeout_support.py'}
 for name,digest in old['source_hashes'].items():
  if name not in allowed:assert rs.sha(R/name)==digest
 def passed(name):checks.append({'name':name,'status':'PASS'})
 passed('All previously accepted measurement/native/reader/timer/gate paths unchanged;41 checks reused')
 # Secondary support cleanup must not turn a domain error into a parser error.
 fixture=base/'support';(fixture/'reports').mkdir(parents=True);old_root,old_save=rc.ROOT,rc.save;rc.ROOT=fixture
 def fail_fee(path,value):
  if pathlib.Path(path).name.startswith('preparation-'):raise OSError('SECONDARY_SUPPORT_FEE_ERROR')
  rs.save(path,value)
 rc.save=fail_fee
 try:
  try:rc.CPU_call('fixture',lambda:(_ for _ in ()).throw(rc.DomainGateError('FIRST_DOMAIN_GATE')))
  except rc.DomainGateError as error:assert str(error)=='FIRST_DOMAIN_GATE'
  else:raise AssertionError('Primary domain error masked')
 finally:rc.ROOT=old_root;rc.save=old_save
 assert rs.read(fixture/'reports/CPU_SUPPORT_CLEANUP-fixture.json')['primary_error']['type']=='DomainGateError';passed('CPU support keeps original domain failure and separate cleanup/elapsed fee evidence')
 # Resolve an already accepted report only from its exact old immutable timer.
 fixture=base/'report-hold';(fixture/'reports/case-0').mkdir(parents=True);rs.save(fixture/'PERFORMANCE_PROTOCOL.json',{'fixture':True});d=fixture/'reports/case-0';rs.save(d/'CASE_REQUIRED_COMPLETE.json',{'case':'fixture0','status':'REQUIRED_COMPLETION_DURABLE'});rs.save(d/'CASE_ACCEPTED.json',{'status':'PASS','case':'fixture0','protocol_sha256':rs.sha(fixture/'PERFORMANCE_PROTOCOL.json'),'required_completion_sha256':rs.sha(d/'CASE_REQUIRED_COMPLETE.json')});rs.save(fixture/'reports/HOLD.json',{'status':'ACTIVE','case':'fixture0','issue_file':'immutable-first-error-fixture'});saved=(rc.ROOT,rc.protocol_check);rc.ROOT=fixture;rc.protocol_check=lambda:{}
 try:rc.resolve_already_accepted_hold(0);assert rs.read(fixture/'reports/HOLD.json')['status'].startswith('RESOLVED')
 finally:rc.ROOT,rc.protocol_check=saved
 passed('Post-acceptance report cleanup can resolve without deleting first issue or repeating GPU')
 # Real local children exercise both pre-delivery and whole-wrapper deadlines.
 child=base/'local_child.py';child.write_text("import pathlib,sys,time\nmode=sys.argv[1];p=pathlib.Path(sys.argv[2])\nif mode!='no-request':p.write_text('REQUEST',encoding='utf-8')\nprint('LOCAL_CPU_FIXTURE',flush=True)\ntime.sleep(.02 if mode=='normal' else 2)\n",encoding='utf-8')
 for mode,expected in [('normal',False),('no-request',True),('after-request',True)]:
  folder=base/mode;folder.mkdir();request=folder/'request';caught=False
  try:result=launch([sys.executable,'-B',str(child),mode,str(request)],folder,request.exists,startup_seconds=.15,whole_seconds=.3);assert result.returncode==0
  except subprocess.TimeoutExpired:caught=True
  assert caught==expected;passed('Local actual child supervisor: '+mode)
 # Timeout before registration cannot have sent a packet; its CPU cost stays.
 fixture=base/'pre-registration';(fixture/'reports/case-0').mkdir(parents=True);rs.save(fixture/'reports/case-0/CASE_TIMING_START.json',{'monotonic_ns':time.monotonic_ns()-1000000});old_ts=ts.ROOT;ts.ROOT=fixture
 try:proof=ts.reconcile(0,TimeoutError('fixture'));assert not proof['server_job_possible'];assert list((fixture/'reports').glob('preparation-predispatch-timeout-*.json'))
 finally:ts.ROOT=old_ts
 passed('Pre-registration timeout is booked CPU; no false GPU ticket or remote mutation')
 # Timeout after registration but before REQUEST: original job wall is kept,
 # an unrelated/live lock is never released and no server is queried.
 fixture=base/'before-request';project=fixture/'project';(fixture/'reports/case-0').mkdir(parents=True);(fixture/'reports/job-fixture').mkdir();(project/'research/autonomy').mkdir(parents=True);rs.save(fixture/'reports/case-0/CASE_TIMING_START.json',{'monotonic_ns':time.monotonic_ns()-1000000});rs.save(fixture/'reports/benchmark-registration-00.json',{'run_case':'fixture'});rs.save(project/'research/autonomy/job.lock',{'case':'fixture','pid':99999999,'created':0});saved_ts=(ts.ROOT,ts.PROJECT);ts.ROOT=fixture;ts.PROJECT=project
 try:proof=ts.reconcile(0,TimeoutError('fixture'));assert proof['terminal_proven'];assert rs.read(fixture/'reports/job-fixture/receipt.json')['charged_seconds']>0;assert not (project/'research/autonomy/job.lock').exists()
 finally:ts.ROOT,ts.PROJECT=saved_ts
 passed('Never-delivered registered job retains fee and safely closes only dead matching owned lock')
 policy=rs.read(PROJECT/'research/autonomy/policy.json');scope=rs.read(R/'B4_SCOPE.json');changed=proposed_policy(policy,scope);expected=copy.deepcopy(policy);expected['budget']['cpu_job_wall_hours_max']=scope['project_CPU_cap'];assert changed==expected and policy['budget']['cpu_job_wall_hours_max']==77;passed('Activation changes only prospective CPU cap; old input and final reserves untouched')
 bad=copy.deepcopy(policy);bad['budget']['cpu_job_wall_hours_reserved_final']=11
 try:proposed_policy(bad,scope)
 except ValueError:pass
 else:raise AssertionError('Reserve changed')
 passed('Activation refuses changed protected reserve')
 before=rs.sha(PROJECT/'research/autonomy/policy.json');result=subprocess.run([sys.executable,'-B',str(R/'activate_budget.py')],capture_output=True,text=True,timeout=15);assert result.returncode and 'B4_AUTHORITY.json' in result.stderr;assert rs.sha(PROJECT/'research/autonomy/policy.json')==before;passed('Actual activation CLI refuses missing primary exact authority before any policy write')
 out={**old,'status':'PASS','checks':old['checks']+checks,'count':old['count']+len(checks),'source_hashes':{p.name:rs.sha(p) for p in R.glob('*.py')},'previous41_check_report_sha256':rs.sha(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json'),'new_targeted_checks':checks,'targeted_wall_seconds':time.monotonic()-begin,'new_GPU_jobs':0}
 previous=R/'reports/CPU_DIFFERENCE_ACCEPTANCE-v2.json';previous.write_bytes((R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json').read_bytes());(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps({'status':'PASS','count':out['count'],'targeted_checks':len(checks),'targeted_wall_seconds':out['targeted_wall_seconds'],'new_GPU_jobs':0}))
if __name__=='__main__':
 began=time.monotonic()
 try:main()
 finally:rs.save(R/'reports'/('preparation-final-controls-'+str(time.time_ns())+'.json'),{'aggregation_id':'framework-v16-final-controls-'+str(time.time_ns()),'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
