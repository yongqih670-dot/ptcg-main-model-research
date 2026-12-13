"""Finite foreground continuation of this engineering task, never science."""
import argparse,datetime,json,subprocess,sys,time
from pathlib import Path
from performance import ROOT,read,validate_complete,qualification_binding,freeze,report
parser=argparse.ArgumentParser();parser.add_argument('--A',required=True);args=parser.parse_args()
started=time.monotonic();journal=ROOT/'reports/QUALIFICATION_AND_EIGHT_PROGRESS.json'
if journal.exists() or (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('No duplicate foreground executor or protocol restart')
def publish(phase,**fields):
 value={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'wall_seconds':time.monotonic()-started,'science_credit':0,**fields}
 temporary=journal.with_suffix('.partial');temporary.write_text(json.dumps(value,indent=2),encoding='utf-8');temporary.replace(journal)
 print(json.dumps(value),flush=True)
try:
 publish('WAIT_EXISTING_A',A=args.A,maximum_wait_seconds=6000)
 folder=ROOT/'reports'/('job-'+args.A)
 while not (folder/'receipt.json').exists():
  if time.monotonic()-started>6000:raise TimeoutError('Finite existing-A completion wait')
  time.sleep(1)
 receipt=read(folder/'receipt.json')
 if receipt['terminal_proven'] is not True:raise ValueError('Existing A needs explicit terminal reconciliation; do not start B')
 validate_complete(read(folder/'stdout.json'),'A','candidate');qualification_binding(folder)
 publish('A_COMPLETE_START_B',A=args.A)
 before=set((ROOT/'reports').glob('job-*'))
 command=[sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','candidate','--kind','GPU','--seconds','5400','--reserve-gib','6','--cores','4','--interactive-archive','--qualification']
 with (ROOT/'reports/B_QUALIFICATION_LAUNCH.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/B_QUALIFICATION_LAUNCH.stderr').open('x',encoding='utf-8') as err:
  result=subprocess.run(command,stdout=out,stderr=err,timeout=5700)
 after=set((ROOT/'reports').glob('job-*'))-before
 if len(after)!=1:raise ValueError('Exactly one B qualification wrapper required')
 bfolder=after.pop();b=bfolder.name.removeprefix('job-')
 if result.returncode:raise RuntimeError('Full B qualification failed; preserve all bytes and fees')
 validate_complete(read(bfolder/'stdout.json'),'B','candidate');qualification_binding(bfolder)
 publish('B_COMPLETE_FREEZE',A=args.A,B=b)
 protocol=freeze(args.A,b)
 publish('FROZEN_EIGHT_RUNNING',A=args.A,B=b,forecast_GPU_seconds=protocol['forecast8_GPU_seconds'])
 with (ROOT/'reports/FROZEN_EXECUTOR.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/FROZEN_EXECUTOR.stderr').open('x',encoding='utf-8') as err:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_frozen_eight.py')],stdout=out,stderr=err,timeout=protocol['forecast8_GPU_seconds']+8*360+120)
 if result.returncode:raise RuntimeError('Frozen eight stopped; no failed-case replacement permitted')
 publish('EIGHT_COMPLETE_VERIFY_FULL_STATE',A=args.A,B=b)
 result=report()
 publish('PERFORMANCE_COMPLETE_ARCHIVE_PENDING',A=args.A,B=b,performance_status=result['status'],all_gates_passed=result['passed'])
except BaseException as exc:
 publish('STOPPED_PRESERVE_ALL_EVIDENCE',error_type=type(exc).__name__,error=str(exc))
 raise
