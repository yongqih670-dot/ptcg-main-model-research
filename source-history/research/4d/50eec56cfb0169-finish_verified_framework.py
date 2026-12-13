"""Finite CPU proof -> full archive -> fresh A/B -> immutable eight chain."""
import argparse,datetime,json,subprocess,sys,time
from performance import ROOT,read,sha,save_new,validate_complete,qualification_binding,freeze,report
p=argparse.ArgumentParser();p.add_argument('--clock-case',required=True);p.add_argument('--label',required=True);p.add_argument('--reuse-wire-case');a=p.parse_args()
if not a.label.isdecimal():raise ValueError('Unique numeric chain label required')
started=time.monotonic();stage=0;project=ROOT.parents[4];journal=ROOT/'reports'/('VERIFIED_FRAMEWORK_PROGRESS-'+a.label+'.json')
if journal.exists() or (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('No finite chain/frozen batch replacement')
def publish(phase,**extra):
 global stage
 row={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-started,'science_credit':0,**extra}
 save_new(ROOT/'reports'/f'verified-chain-{a.label}-stage-{stage:02d}.json',row);stage+=1;journal.write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
def completed(case):
 folder=ROOT/'reports'/('job-'+case);value=read(folder/'stdout.json');receipt=read(folder/'receipt.json')
 if not receipt['terminal_proven'] or value['returncode'] or value['terminal']['MainPID']!='0' or value.get('summary',{}).get('status')!='PASS':raise ValueError('Actual complete PASS required: '+case)
 return value
def run(label,worker,arguments,kind,seconds,reserve,cores,qualification=False,archive_case=None):
 before=set((ROOT/'reports').glob('job-*'));command=[sys.executable,'-B',str(ROOT/'run_job.py'),worker,*arguments,'--kind',kind,'--seconds',str(seconds),'--reserve-gib',str(reserve),'--cores',str(cores),'--interactive-archive']
 if qualification:command.append('--qualification')
 if archive_case:command.extend(['--archive-case',archive_case])
 with (ROOT/'reports'/f'verified-chain-{a.label}-{label}.stdout').open('x') as out,(ROOT/'reports'/f'verified-chain-{a.label}-{label}.stderr').open('x') as err:
  result=subprocess.run(command,stdout=out,stderr=err,timeout=seconds+300)
 after=set((ROOT/'reports').glob('job-*'))-before
 if len(after)!=1 or result.returncode:raise RuntimeError(label+' failed; preserve original results and stop without replacement')
 case=after.pop().name.removeprefix('job-');return case,completed(case)
def archive_proof(case,value):
 from archive_index import existing_sources
 sys.path.insert(0,str(project));from ptcg_lab.archive_compressed import verify_archive
 summary=value['summary'];ref=summary['catalog_reference'];source=existing_sources()[ref['sha256']]
 if not isinstance(source,dict) or source['ack']['bytes']!=ref['bytes']:raise ValueError('Actual full original-byte catalog ACK absent')
 catalog=json.loads(verify_archive(source['archive_root'],source['ack'],collect=True));original='framework-v4-20261106T205135Z-615d0cac82';prefix='packet/'+original+'/'
 required={'ticket.json','result.json','packet/full_worker.py',*[prefix+x for x in ('expected-0.pt','expected-1.pt','final-engineering-state.pt','cold-0.json','cold-1.json','cold-source-point-0.json','cold-source-point-1.json','recovery-v2.json','full-update.json')]}
 rows=catalog['files'];names={row['path'] for row in rows}
 if catalog['source_case']!=original or not catalog['all_original_server_bytes_freshly_hashed'] or catalog['originals_evicted']!=0 or not required<=names or any(row.get('full_server_hash_verified') is not True for row in rows):raise ValueError('Complete genuine failed-case original catalog incomplete')
 for slot in ('0','1'):
  cold=prefix+'cold-sources/'+slot+'/'+original+'/'
  if cold+'recovery-v2.json' not in names or not any(name.startswith(cold+'objects/model-') for name in names):raise ValueError('Authentic earlier cold model/index missing')
 if summary['all_original_file_count']!=len(rows) or summary['all_original_bytes']!=sum(row['bytes'] for row in rows) or summary['all_original_bytes']<2*2**30:raise ValueError('Actual full-size catalog count/bytes differ')
 proof={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'archive_case':case,'original_case':original,'report_sha256':sha(ROOT/'reports'/('job-'+case)/'stdout.json'),'catalog_sha256':ref['sha256'],'catalog_required_original_paths_verified':True,'all_catalog_entries_fresh_server_hash_verified':True,'authentic_cold_model_and_indices_present':True,'original_file_count':len(rows),'original_bytes':summary['all_original_bytes'],'original_case_still_failed_and_original_fees_unchanged':True,'science_credit':0}
 save_new(ROOT/'reports/FULL_CASE_ARCHIVE_ACCEPTANCE.json',proof);return proof
try:
 publish('WAIT_ACTUAL_COMPLETE_SAVE_CLOCK',clock_case=a.clock_case)
 folder=ROOT/'reports'/('job-'+a.clock_case)
 while not (folder/'receipt.json').exists() or (project/'research/autonomy/job.lock').exists():
  if time.monotonic()-started>900:raise TimeoutError('Finite CPU clock completion wait')
  time.sleep(1)
 clock=completed(a.clock_case)['summary']
 if not clock.get('actual_new_durable_and_ACK_alignment') or clock.get('explicit_trace_replay',{}).get('actual_Cadence_decision')!='continue' or len(clock.get('two_fresh_process_archived_cold_points',[]))!=2:raise ValueError('Actual new complete-save reserve/ACK/cold proof missing')
 for path in ('archive_alignment.py','repair_fixture_worker.py'):
  old=next(x for x in read(folder/'manifest.json') if x['path']==path)
  if sha(ROOT/path)!=old['sha256']:raise ValueError('Actual CPU clock bytes drifted')
 publish('CLOCK_PASS_START_ACTUAL_BASE_SELECTION_WIRE')
 if a.reuse_wire_case:
  wire=a.reuse_wire_case;value=completed(wire)
  manifest={x['path']:x for x in read(ROOT/'reports'/('job-'+wire)/'manifest.json')}
  from performance import sources,EXECUTION_ROOTS,EXTRAS
  for name,ref in sources().items():
   if name in EXECUTION_ROOTS or name in EXTRAS or name=='base_selection_wire_worker.py' or name.startswith(('baseline/','candidate/','tests/')):
    if manifest.get(name,{}).get('sha256')!=ref['sha256']:raise ValueError('Accepted CPU wire execution/input bytes drifted: '+name)
  publish('REUSED_IDENTICAL_COMPLETE_CPU_WIRE',wire_case=wire,original_receipt_sha256=sha(ROOT/'reports'/('job-'+wire)/'receipt.json'))
 else:wire,value=run('wire','base_selection_wire_worker.py',[],'CPU',1800,1,1)
 if not value['summary'].get('expected_earlier_model_and_final_model_selected') or not value['summary'].get('no_cross_case_initial_cache'):raise ValueError('Actual two-base discrimination/uncached wire proof missing')
 publish('WIRE_PASS_START_FULL_SIZE_ORIGINAL_CASE_ARCHIVE',wire_case=wire)
 archived,value=run('large-archive','archive_case_worker.py',[],'CPU',1800,1,1,archive_case='framework-v4-20261106T205135Z-615d0cac82');proof=archive_proof(archived,value)
 publish('FULL_SIZE_ARCHIVE_PASS_START_FRESH_A',archive_case=archived,original_bytes=proof['original_bytes'])
 A,value=run('A','checkpoint_watchdog.py',['A','candidate'],'GPU',5400,6,4,True);validate_complete(value,'A','candidate');qualification_binding(ROOT/'reports'/('job-'+A))
 publish('FRESH_A_PASS_START_FRESH_B',A=A)
 B,value=run('B','checkpoint_watchdog.py',['B','candidate'],'GPU',5400,6,4,True);validate_complete(value,'B','candidate');qualification_binding(ROOT/'reports'/('job-'+B))
 publish('FRESH_AB_PASS_FREEZE_EIGHT',A=A,B=B)
 protocol=freeze(A,B);publish('FROZEN_EIGHT_RUNNING',A=A,B=B,forecast_GPU_seconds=protocol['forecast8_GPU_seconds'])
 with (ROOT/'reports'/f'verified-chain-{a.label}-EIGHT.stdout').open('x') as out,(ROOT/'reports'/f'verified-chain-{a.label}-EIGHT.stderr').open('x') as err:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_frozen_eight.py')],stdout=out,stderr=err,timeout=protocol['forecast8_GPU_seconds']+8*360+120)
 if result.returncode:raise RuntimeError('Frozen eight failed; no samples replaced')
 publish('EIGHT_COMPLETE_VERIFY_FULL_STATE',A=A,B=B)
 result=report();publish('PERFORMANCE_COMPLETE_FINAL_ARCHIVES_PENDING',A=A,B=B,status=result['status'],passed=result['passed'])
except BaseException as exc:
 publish('STOPPED_PRESERVE_ALL_EVIDENCE',error_type=type(exc).__name__,error=str(exc));raise
