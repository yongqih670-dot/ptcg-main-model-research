"""New control-path checks; original V13 GPU/V15 full-source proofs reused."""
import ast,copy,datetime,hashlib,importlib,json,pathlib,subprocess,sys,time
R=pathlib.Path(__file__).resolve().parents[1];PROJECT=R.parents[4];sys.path.insert(0,str(R));sys.path.insert(0,str(PROJECT))
import round_scope as rs,case_evidence as ce,round_controller as rc,b4_archive as ba
from failure_policy import classify
from performance import historical_rows
from performance_legacy import gate_metrics
from archive_protocol import plan

def main():
 began=time.monotonic();checks=[];old=R.parent/'v13_20261108_full_B_lifecycle';cpu=R.parent/'v15_20261108_remaining_cpu_archive';fixture=PROJECT/'research/fo_B4_control_fixtures'/str(time.time_ns());fixture.mkdir(parents=True)
 def passed(name):checks.append({'name':name,'status':'PASS'})
 def rejects(name,call):
  try:call()
  except (ValueError,RuntimeError,PermissionError,FileNotFoundError,KeyError):passed(name);return
  raise AssertionError('Invalid new B4 control accepted: '+name)
 for name in ['full_worker.py','checkpoint_watchdog.py','runtime.py','real_inputs.py','native_replay.py','full_parity.py','cold_points.py','closeout_bundle.py','archive_controller.py','process_exit_guard.py','idle_gpu_sensor.py']:
  assert (R/name).read_bytes()==(old/name).read_bytes()
 for arm in ['baseline','candidate']:
  for p in (old/arm).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:assert p.read_bytes()==(R/arm/p.relative_to(old/arm)).read_bytes()
 passed('Original full GPU worker/native/PPO/FP32/monitor/RSS and both complete trees byte exact')
 def functions(p,names):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(p.read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name in names}
 names=['validate_scope','validate_role','validate_authority'];assert functions(R/'round_scope.py',names)==functions(R/'remote_job.py',names);passed('Actual local/remote role and authority validators AST identical')
 def classes(p):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(p.read_bytes()).body if isinstance(n,ast.ClassDef)}
 assert classes(R/'bounded_cpu_client.py')==classes(cpu/'client.py') and (R/'server_readonly.py').read_bytes()==(cpu/'server_readonly.py').read_bytes();passed('Accepted V15 exact reader/sink/deadline/error-priority bodies reused')
 scope=rs.read(R/'B4_SCOPE.json');rs.validate_scope(scope)
 rejects('Nonfinite CPU budget',lambda:rs.validate_scope({**scope,'project_CPU_cap':float('inf')}))
 for i,v in enumerate(rs.ORDER):rs.validate_role('GPU','checkpoint_watchdog.py',['B',v],9960,4,True,i)
 passed('Exactly four ABBA B roles')
 for name,args in [('A cannot enter B round',('GPU','checkpoint_watchdog.py',['A','baseline'],9960,4,True,0)),('wrong arm order',('GPU','checkpoint_watchdog.py',['B','baseline'],9960,4,True,1)),('fifth GPU',('GPU','checkpoint_watchdog.py',['B','baseline'],9960,4,True,4)),('CPU through GPU entry',('CPU','checkpoint_watchdog.py',['B','baseline'],9960,4,True,0)),('unguarded raw worker',('GPU','full_worker.py',['B','baseline'],9960,4,True,0)),('longer ticket',('GPU','checkpoint_watchdog.py',['B','baseline'],9961,4,True,0))]:rejects(name,lambda args=args:rs.validate_role(*args))
 direct={'schema':1,'status':'CONFIRMED_BY_PRIMARY_HUMAN','source_kind':'primary_user_message_or_reply','scope':scope['scope'],'scope_sha256':'fixture','plan_sha256':rs.PLAN_SHA,'GPU_jobs_max':4,'GPU_whole_seconds_max':10200,'GPU_total_seconds_max':40800,'CPU_total_seconds_max':scope['CPU_total_seconds_max'],'project_CPU_cap':scope['project_CPU_cap'],'attempts_max':1,'science_credit':0,'automatic_replacement_round':False,'direct_user_text':'CPU-only authority validator fixture; NOT real approval','source_event':'CPU-fixture'}
 rs.validate_authority(direct,'fixture',scope);rejects('Delegation is not numeric authority',lambda:rs.validate_authority({**direct,'source_kind':'app_handoff'},'fixture',scope));rejects('Old single-case authority cannot enter',lambda:rs.validate_authority({**direct,'GPU_jobs_max':1},'fixture',scope));rejects('Old CPU78 exception cannot enter',lambda:rs.validate_authority({**direct,'project_CPU_cap':78},'fixture',scope))
 e={'native0':True,'full_numeric_restore_checkpoint_monitor_pass':True,'complete_originals_and_ACKs':True,'frozen_timer_complete':True,'measurement_sources_unchanged':True,'exception_outside_frozen_timer':True,'report_only':True}
 assert classify(e)=='A_HOLD_REPORT_RECONSTRUCTION_ONLY';passed('Only fully completed immutable outside-timer report error may hold')
 for field in ['native0','complete_originals_and_ACKs','frozen_timer_complete','measurement_sources_unchanged']:assert classify({**e,field:False})!='A_HOLD_REPORT_RECONSTRUCTION_ONLY'
 passed('Missing native/archive/timer/source proof cannot be display-only')
 assert classify({**e,'monitor_pass':False})=='C_INVALID_STOP_GPU';assert classify({**e,'numerical_pass':False})=='C_INVALID_STOP_GPU';assert classify({**e,'requires_measurement_code_change':True})=='C_INVALID_STOP_GPU';passed('Numerical/monitor/source changes stop despite completed marker')
 b={'archive_or_transport_incomplete':True,'original_ticket_predeclared_completion':True,'within_original_hard_limits':True};assert classify(b)=='B_SAME_TICKET_BOUNDED_COMPLETION_ONLY';assert classify({**b,'within_original_hard_limits':False})=='B_INVALID_STOP_GPU';assert classify({**b,'original_ticket_predeclared_completion':False})=='B_INVALID_STOP_GPU';passed('Incomplete archival only within same predeclared still-live bounds')
 assert classify({**e,'archive_or_transport_incomplete':True})=='B_INVALID_STOP_GPU';passed('Contradictory complete/incomplete evidence fails closed')
 # The real accepted original is consumed only to validate this new adapter.
 original_folder=old/'reports/job-framework-v13-20261108T100047Z-3c0908958c';raw=rs.read(original_folder/'stdout.json');s=raw['summary'];ar=rs.read(original_folder/'archive-receipt.json');protocol={'environment':s['environment'],'expected_positive_optimizer_steps':s['positive_optimizer_steps'],'expected_actual_batch_sizes':s['actual_batch_sizes'],'initial_archive_cache_by_arm':{'B':{'policy':ar['initial_cache_policy'],'hashes':ar['initial_cache_hashes']}},'order':[{'variant':v} for v in rs.ORDER],'required_artifacts':rs.read(old/'reports/FULL_ARTIFACT_CONTRACT.json')['required_files']}
 ce.validate_gpu(original_folder,'candidate',protocol);passed('New consumer reads real complete V13 full8335/native0/two-cold/ACK workload')
 original_reader=ce.read_job_report
 for name,mutation in [('Missing cold point',lambda q:q['summary'].update(two_fresh_process_cold_points=[])),('Missing complete ACK',lambda q:q['summary']['extra_evidence_full_ACK'].update(complete=False)),('Stale monitoring',lambda q:q['shared_GPU_load'].update(maximum_gap_seconds=6)),('Missing monitoring coverage',lambda q:q['shared_GPU_load'].update(coverage=.98)),('Wrong native exit',lambda q:q['terminal'].update(ExecMainStatus='15')),('Wrong successful unique',lambda q:q['summary'].update(successful_first_epoch_unique=8334))]:
  bad=copy.deepcopy(raw);mutation(bad);ce.read_job_report=lambda folder,bad=bad:bad;rejects(name,lambda:ce.validate_gpu(original_folder,'candidate',protocol))
 ce.read_job_report=original_reader
 # Minimal original metadata copies for timer/report-adapter integration;
 # weights/large source originals are not recopied or re-archived.
 (fixture/'reports/case-1').mkdir(parents=True);folder=fixture/'reports'/original_folder.name;folder.mkdir()
 for name in ['stdout.json','receipt.json','archive-receipt.json']:(folder/name).write_bytes((original_folder/name).read_bytes())
 rs.save(fixture/'PERFORMANCE_PROTOCOL.json',protocol);case_dir=fixture/'reports/case-1';catalog=rs.read(cpu/'reports/ACTUAL_CPU_ARCHIVAL_ACCEPTANCE.json')['sources'][raw['ticket']['case']];rs.save(case_dir/'COMPLETE_ORIGINAL_CATALOG.json',catalog);rs.save(case_dir/'CPU_ARCHIVE_COST.json',{'status':'PASS','terminal_proven':True,'charged_seconds':762.797});rs.save(case_dir/'VERIFIED_ORIGINALS.json',rs.read(cpu/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json'))
 original_ce_root=ce.ROOT;ce.ROOT=fixture;marker=ce.complete_required(1,raw['ticket']['case'],folder,protocol,time.monotonic_ns()-10000000);assert marker['primary_end_to_end_seconds']>0;passed('Timer sealed only after required CPU catalog/durable originals/native0')
 rs.save(fixture/'reports/benchmark-registration-01.json',{'run_case':raw['ticket']['case'],'variant':'candidate'});parse_begin=time.monotonic();w=ce.witness(1);trace_wall=time.monotonic()-parse_begin;assert w['status']=='PASS' and w['primary_end_to_end_seconds']==marker['primary_end_to_end_seconds'];passed('Actual original XML report adapter consumes complete catalog and preserves immutable timer')
 original_rc_root=rc.ROOT;original_check=rc.protocol_check;rc.ROOT=fixture;rc.protocol_check=lambda:protocol;assert rc.resume_report_entrance(1)==case_dir;passed('Completed report resume keeps same registration and never launches GPU')
 path=case_dir/'CASE_REQUIRED_COMPLETE.json';missing=case_dir/'CASE_REQUIRED_COMPLETE.saved.json';path.rename(missing);rejects('Incomplete case cannot enter report-only resume',lambda:rc.resume_report_entrance(1));missing.rename(path);rc.ROOT=original_rc_root;rc.protocol_check=original_check;ce.ROOT=original_ce_root
 assert w['actual_required_artifact_semantics']['all_required_originals']==23;passed('All23 actual required artifact semantics include full update/real snapshot/league/independent cold/full parity')
 import original_semantics as sem
 broken=copy.deepcopy(catalog);broken['files']=[r for r in broken['files'] if not r['path'].endswith('/TR17-selfplay-snapshot-audit.json')];rejects('Missing actual snapshot cannot be a completed case',lambda:sem.check(broken,rs.read(case_dir/'VERIFIED_ORIGINALS.json'),raw['ticket']['case'],protocol['required_artifacts']))
 # Exercise the actual per-case registration gate with no GPU or authority
 # bypass outside this explicitly isolated local fixture.
 gate=fixture/'gate';(gate/'reports').mkdir(parents=True);rs.save(gate/'PERFORMANCE_PROTOCOL.json',protocol);old_rs_root=rs.ROOT;old_rs_check=rs.protocol_check;rs.ROOT=gate;rs.protocol_check=lambda:protocol
 rs.admit_case(0,'baseline','CPU-fixture-case0');rejects('Next GPU blocked until prior full acceptance',lambda:rs.admit_case(1,'candidate','CPU-fixture-case1'));(gate/'reports/case-0').mkdir();rs.save(gate/'reports/case-0/CASE_REQUIRED_COMPLETE.json',{'CPU_fixture':True});rs.save(gate/'reports/case-0/CASE_ACCEPTED.json',{'status':'PASS','case':'CPU-fixture-case0','protocol_sha256':rs.sha(gate/'PERFORMANCE_PROTOCOL.json'),'required_completion_sha256':rs.sha(gate/'reports/case-0/CASE_REQUIRED_COMPLETE.json')});rs.admit_case(1,'candidate','CPU-fixture-case1');rejects('No repeat of an already registered logical case',lambda:rs.admit_case(1,'candidate','CPU-fixture-repeat'));rs.save(gate/'reports/HOLD.json',{'status':'ACTIVE'});rejects('Active anomaly blocks subsequent GPU registration',lambda:rs.admit_case(2,'candidate','CPU-fixture-case2'));rs.ROOT=old_rs_root;rs.protocol_check=old_rs_check;passed('Full per-case gate only advances once after acceptance')
 # Actual new GPU launcher cleanup branch: injected pre-network admission
 # error plus independent cleanup failure. No SSH or GPU can be reached.
 import run_job as launcher
 role=fixture/'GPU-role';(role/'reports').mkdir(parents=True);proj=fixture/'GPU-project';(proj/'research/autonomy').mkdir(parents=True);rs.save(proj/'research/autonomy/state.json',{'active_job':None,'active_run_id':None});saved=(launcher.ROOT,launcher.PROJECT,launcher.authority,launcher.protocol_check,launcher.admit_case,launcher.latch,sys.argv)
 launcher.ROOT=role;launcher.PROJECT=proj;launcher.authority=lambda root:True;launcher.protocol_check=lambda:{};launcher.admit_case=lambda *a:(_ for _ in ()).throw(ValueError('FIRST_ADMISSION_ERROR'));launcher.latch=lambda *a:(_ for _ in ()).throw(OSError('SECONDARY_HOLD_ERROR'));sys.argv=['run_job.py','checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','9960','--cores','4','--reserve-gib','6','--interactive-archive','--b4-case','0']
 try:launcher.main()
 except ValueError as error:assert str(error)=='FIRST_ADMISSION_ERROR'
 else:raise AssertionError('Original GPU control exception was lost')
 finally:launcher.ROOT,launcher.PROJECT,launcher.authority,launcher.protocol_check,launcher.admit_case,launcher.latch,sys.argv=saved
 fee=next((role/'reports').glob('job-*/receipt.json'));assert rs.read(fee.parent/'CLEANUP_EXCEPTIONS.json')['primary_error_retained'];assert not (proj/'research/autonomy/job.lock').exists();passed('Actual GPU launcher preserves first error, independent cleanup error, fee and owned-lock closure without SSH/GPU')
 # Independent synthetic gate fixture explicitly demonstrates why required
 # CPU archival cannot be dropped from primary performance timing.
 a=historical_rows();base={'arm':'B','RSS_bytes':10,'cold_seconds':2,'retained_bytes':100};gpu=[{**base,'variant':v,'end_to_end_seconds':t} for v,t in zip(rs.ORDER,[200,160,162,202])];assert gate_metrics(a+gpu)['gates']['B_end_to_end_15pct'];whole=[{**row,'end_to_end_seconds':row['end_to_end_seconds']+500} for row in gpu];assert not gate_metrics(a+whole)['gates']['B_end_to_end_15pct'];passed('Adding required CPU original archival can change15pct result; no GPU-only metric substitution')
 # New archive wrapper retains the first error even if fee/cleanup fails.
 arc=object.__new__(ba.CaseArchive);arc.start=time.monotonic();arc.case='CPU-fixture';arc.id='CPU-fixture';arc.folder=fixture/'archive-primary-failure';arc.folder.mkdir();arc.terminal=False;arc.rpc=lambda request:(_ for _ in ()).throw(ValueError('FIRST_TRANSFER_ERROR'));original_save=ba.save
 def fail_fee(path,value):
  if pathlib.Path(path).name=='CPU_ARCHIVE_COST.json':raise OSError('SECONDARY_FEE_WRITE_ERROR')
  original_save(path,value)
 ba.save=fail_fee
 try:arc.run()
 except ValueError as error:assert str(error)=='FIRST_TRANSFER_ERROR'
 else:raise AssertionError('Primary transport failure lost')
 finally:ba.save=original_save
 assert rs.read(arc.folder/'ARCHIVE_CLEANUP_EXCEPTION.json')['primary_error_retained'];passed('Archive first exception and cleanup error separately retained with real elapsed fee evidence')
 # Full final-state CPU consumer: one accepted reference, no optimizer or GPU.
 import_begin=time.monotonic();import torch;torch.set_num_threads(1)
 from ptcg_lab.archive_compressed import verify_archive
 from archive_index import existing_sources
 ref=s['extra_evidence_full_ACK']['original_file_references']['final-engineering-state.pt'];acks=[json.loads(line) for line in (original_folder/'actual-archive-ACKs.jsonl').read_text().splitlines()];ack=next(x for x in acks if x['sha256']==ref['sha256']);load_begin=time.monotonic();import io;state=torch.load(io.BytesIO(verify_archive(original_folder/'full-archive',ack,collect=True)),map_location='cpu',weights_only=False);load_wall=time.monotonic()-load_begin
 import types,importlib
 package=types.ModuleType('_b4_fixture_math');package.__path__=[str(R/'baseline/ptcg_lab')];sys.modules[package.__name__]=package;error=importlib.import_module(package.__name__+'.tr17_gpu_checks').error;compare_begin=time.monotonic();assert error(state,copy.deepcopy(state))==0;compare_wall=time.monotonic()-compare_begin;numeric_wall=time.monotonic()-import_begin;passed('Actual retained full model/Adam/RNG file schema and unchanged CPU state comparator consumer')
 del state
 # This scope has no numeric approval: even exact valid role must stop
 # before any case directory/registration/SSH can be created.
 count_before=len(list((R/'reports').glob('benchmark-registration-*.json')));result=subprocess.run([sys.executable,'-B',str(R/'run_job.py'),'checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','9960','--cores','4','--reserve-gib','6','--interactive-archive','--b4-case','0'],capture_output=True,text=True,timeout=15);assert result.returncode and 'B4_AUTHORITY.json' in result.stderr;assert len(list((R/'reports').glob('benchmark-registration-*.json')))==count_before;passed('Real CLI refuses exact GPU role before primary numeric authority; zero registrations/SSH')
 report={'status':'PASS','checks':checks,'count':len(checks),'source_hashes':{p.name:rs.sha(p) for p in R.glob('*.py')},'actual_fixture_report_parse_wall_seconds':trace_wall,'actual_final_state_load_seconds':load_wall,'actual_clone_and_state_compare_seconds':compare_wall,'actual_numeric_consumer_total_seconds':numeric_wall,'actual_wall_seconds':time.monotonic()-began,'fixture_root':str(fixture),'fixture_scope':'Only local new control/report consumer; V13 real GPU and V15 full-source evidence reused, no new GPU or original full archive run','new_GPU_jobs':0};rs.save(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json',report);print(json.dumps({k:v for k,v in report.items() if k not in ['checks','source_hashes']}))
if __name__=='__main__':
 started=time.monotonic()
 try:main()
 finally:rs.save(R/'reports'/('preparation-CPU-difference-'+str(time.time_ns())+'.json'),{'aggregation_id':'framework-v16-CPU-difference-'+str(time.time_ns()),'kind':'CPU','charged_seconds':time.monotonic()-started,'science_credit':0})
