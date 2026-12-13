"""Finite serial gate chain: actual wire, durable alignment, fresh A/B, eight.

No failed-case replacement, scientific controller, detached child or resume.
"""
import argparse,datetime,json,subprocess,sys,time
from performance import ROOT,read,save_new,validate_complete,qualification_binding,freeze,report
p=argparse.ArgumentParser();p.add_argument('--wire-case',required=True);p.add_argument('--label',required=True);a=p.parse_args()
if not a.label.isdecimal():raise ValueError('Unique numeric journal label required')
started=time.monotonic();stage=0;project=ROOT.parents[4];journal=ROOT/'reports'/('DATA_WIRE_FORWARD_PROGRESS-'+a.label+'.json')
if journal.exists() or (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('Never rerun a finite gate chain or replace frozen cases')
def publish(phase,**extra):
 global stage
 row={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-started,'science_credit':0,**extra}
 save_new(ROOT/'reports'/f'data-wire-chain-{a.label}-stage-{stage:02d}.json',row);stage+=1;journal.write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
def completed(case):
 folder=ROOT/'reports'/('job-'+case);value=read(folder/'stdout.json')
 if not read(folder/'receipt.json')['terminal_proven'] or value['returncode'] or value['terminal']['MainPID']!='0' or value.get('summary',{}).get('status')!='PASS':raise ValueError('Gate case not complete PASS: '+case)
 return value
def run(label,worker,arguments,kind,seconds,reserve,cores,qualification=False):
 before=set((ROOT/'reports').glob('job-*'));command=[sys.executable,'-B',str(ROOT/'run_job.py'),worker,*arguments,'--kind',kind,'--seconds',str(seconds),'--reserve-gib',str(reserve),'--cores',str(cores),'--interactive-archive']
 if qualification:command.append('--qualification')
 with (ROOT/'reports'/f'data-wire-chain-{a.label}-{label}.stdout').open('x') as out,(ROOT/'reports'/f'data-wire-chain-{a.label}-{label}.stderr').open('x') as err:
  result=subprocess.run(command,stdout=out,stderr=err,timeout=seconds+300)
 after=set((ROOT/'reports').glob('job-*'))-before
 if len(after)!=1 or result.returncode:raise RuntimeError(label+' failed; preserve exact original result and stop')
 case=after.pop().name.removeprefix('job-');return case,completed(case)
try:
 publish('WAIT_ACTUAL_SHIFTED_WIRE',wire_case=a.wire_case,maximum_wait_seconds=2400)
 folder=ROOT/'reports'/('job-'+a.wire_case)
 while not (folder/'receipt.json').exists() or (project/'research/autonomy/job.lock').exists():
  if time.monotonic()-started>2400:raise TimeoutError('Bounded wire gate wait')
  time.sleep(1)
 wire=completed(a.wire_case)['summary']
 if wire.get('lossless_wire_delta_stats',{}).get('shifted_data_chunks',0)==0 or not wire.get('no_cross_case_receiver_cache'):raise ValueError('Actual shifted byte transfer missing')
 publish('ACTUAL_WIRE_PASS_START_ALIGNMENT')
 case,value=run('alignment','repair_fixture_worker.py',[],'CPU',300,1,1)
 if not value['summary'].get('actual_new_durable_and_ACK_alignment'):raise ValueError('Real durable plus full ACK alignment missing')
 publish('ACTUAL_ALIGNMENT_PASS_START_FRESH_A',CPU_case=case)
 A,value=run('A','checkpoint_watchdog.py',['A','candidate'],'GPU',5400,6,4,True);validate_complete(value,'A','candidate');qualification_binding(ROOT/'reports'/('job-'+A))
 publish('FRESH_A_PASS_START_FRESH_B',A=A)
 B,value=run('B','checkpoint_watchdog.py',['B','candidate'],'GPU',5400,6,4,True);validate_complete(value,'B','candidate');qualification_binding(ROOT/'reports'/('job-'+B))
 publish('FRESH_AB_COMPLETE_FREEZE',A=A,B=B)
 protocol=freeze(A,B);publish('FROZEN_EIGHT_RUNNING',A=A,B=B,forecast_GPU_seconds=protocol['forecast8_GPU_seconds'])
 with (ROOT/'reports'/f'data-wire-chain-{a.label}-EIGHT.stdout').open('x') as out,(ROOT/'reports'/f'data-wire-chain-{a.label}-EIGHT.stderr').open('x') as err:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_frozen_eight.py')],stdout=out,stderr=err,timeout=protocol['forecast8_GPU_seconds']+8*360+120)
 if result.returncode:raise RuntimeError('Frozen eight failed; no replacements')
 publish('EIGHT_COMPLETE_VERIFY_FULL_STATE',A=A,B=B)
 result=report();publish('PERFORMANCE_COMPLETE_ARCHIVAL_PENDING',A=A,B=B,status=result['status'],passed=result['passed'])
except BaseException as exc:
 publish('STOPPED_PRESERVE_ALL_EVIDENCE',error_type=type(exc).__name__,error=str(exc));raise
