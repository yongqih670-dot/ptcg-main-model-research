"""Finite serial engineering executor after an actual B-only fixture repair."""
import argparse,datetime,hashlib,json,subprocess,sys,time
from performance import ROOT,read,sha,save_new,validate_complete,qualification_binding,a_native_fixture_AST,freeze,report
parser=argparse.ArgumentParser();parser.add_argument('--A',required=True);parser.add_argument('--CPU-case',required=True);parser.add_argument('--label',required=True);args=parser.parse_args()
if not args.label.isdecimal():raise ValueError('Numeric unique executor label required')
started=time.monotonic();journal=ROOT/'reports'/('B_REPAIR_FORWARD_PROGRESS-'+args.label+'.json');project=ROOT.parents[4]
if journal.exists() or (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('No duplicate repair executor or frozen protocol restart')
stage=0
def publish(phase,**fields):
 global stage
 value={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'wall_seconds':time.monotonic()-started,'science_credit':0,**fields}
 save_new(ROOT/'reports'/f'B-repair-executor-{args.label}-stage-{stage:02d}.json',value);stage+=1
 journal.write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value),flush=True)
try:
 publish('WAIT_ACTUAL_CPU_DIFFERENCE',A=args.A,CPU_case=args.CPU_case,maximum_wait_seconds=2400)
 cpu_folder=ROOT/'reports'/('job-'+args.CPU_case)
 while not (cpu_folder/'receipt.json').exists() or (project/'research/autonomy/job.lock').exists():
  if time.monotonic()-started>2400:raise TimeoutError('Finite CPU difference completion wait')
  time.sleep(1)
 cpu=read(cpu_folder/'stdout.json');s=cpu.get('summary',{})
 if read(cpu_folder/'receipt.json')['terminal_proven'] is not True or cpu['returncode']!=0 or cpu['terminal']['MainPID']!='0' or s.get('status')!='PASS':raise ValueError('Actual CPU difference case did not completely pass')
 old=ROOT/'reports/B-native-fixture-repair/native_replay.before.py';new=ROOT/'native_replay.py'
 normalized=a_native_fixture_AST(old.read_bytes())
 if normalized!=a_native_fixture_AST(new.read_bytes()):raise ValueError('A branch changed; do not reuse old A qualification')
 save_new(ROOT/'reports/B-native-fixture-repair/ACCEPTANCE.json',{'status':'ACCEPTED_B_ONLY_SYNTHETIC_API_REPAIR','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'old_source_sha256':sha(old),'new_source_sha256':sha(new),'A_specialized_AST_sha256':hashlib.sha256(normalized.encode()).hexdigest(),'actual_CPU_case':args.CPU_case,'actual_CPU_report_sha256':sha(cpu_folder/'stdout.json'),'science_credit':0,'original_B_failure_and_costs_retained':True,'original_model_PPO_native_input_and_A_path_unchanged':True})
 a_folder=ROOT/'reports'/('job-'+args.A);validate_complete(read(a_folder/'stdout.json'),'A','candidate');binding=qualification_binding(a_folder)
 publish('CPU_DIFFERENCE_PASS_A_EXACT_BRANCH_REUSED_START_NEW_B',A=args.A,CPU_case=args.CPU_case,A_source_binding=binding)
 before=set((ROOT/'reports').glob('job-*'))
 command=[sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','candidate','--kind','GPU','--seconds','5400','--reserve-gib','6','--cores','4','--interactive-archive','--qualification']
 with (ROOT/'reports/B_REPAIRED_QUALIFICATION_LAUNCH.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/B_REPAIRED_QUALIFICATION_LAUNCH.stderr').open('x',encoding='utf-8') as err:
  result=subprocess.run(command,stdout=out,stderr=err,timeout=5700)
 after=set((ROOT/'reports').glob('job-*'))-before
 if len(after)!=1:raise ValueError('Exactly one repaired B wrapper required')
 bfolder=after.pop();b=bfolder.name.removeprefix('job-')
 if result.returncode:raise RuntimeError('Repaired full B qualification failed; preserve all evidence')
 validate_complete(read(bfolder/'stdout.json'),'B','candidate');qualification_binding(bfolder)
 publish('B_COMPLETE_FREEZE',A=args.A,B=b)
 protocol=freeze(args.A,b)
 publish('FROZEN_EIGHT_RUNNING',A=args.A,B=b,forecast_GPU_seconds=protocol['forecast8_GPU_seconds'])
 with (ROOT/'reports/FROZEN_EXECUTOR.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/FROZEN_EXECUTOR.stderr').open('x',encoding='utf-8') as err:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_frozen_eight.py')],stdout=out,stderr=err,timeout=protocol['forecast8_GPU_seconds']+8*360+120)
 if result.returncode:raise RuntimeError('Frozen eight stopped; no failed-case replacement')
 publish('EIGHT_COMPLETE_VERIFY_FULL_STATE',A=args.A,B=b)
 result=report();publish('PERFORMANCE_COMPLETE_ARCHIVE_PENDING',A=args.A,B=b,status=result['status'],all_gates_passed=result['passed'])
except BaseException as exc:
 publish('STOPPED_PRESERVE_ALL_EVIDENCE',error_type=type(exc).__name__,error=str(exc));raise
