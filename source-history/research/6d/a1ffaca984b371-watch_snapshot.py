"""Bounded current-task observation only; no scheduling or second controller."""
import json,pathlib,psutil,re,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
def main():
 p=ROOT/'reports';progress=json.loads((p/'VERIFIED_FRAMEWORK_PROGRESS.json').read_text(encoding='utf-8'));regs=[json.loads(f.read_text(encoding='utf-8')) for f in sorted(p.glob('benchmark-registration-*.json'))]
 row={'at_unix':time.time(),'RAM_GiB':round(psutil.virtual_memory().available/2**30,2),'phase':progress['phase'],'registrations':len(regs),'completed_cases':[]}
 for reg in regs:
  folder=p/('job-'+reg['run_case']);result=folder/'stdout.json';receipt=folder/'receipt.json'
  if result.exists() and receipt.exists():
   actual=json.loads(result.read_text(encoding='utf-8'));fee=json.loads(receipt.read_text());summary=actual.get('summary',{});load=actual.get('shared_GPU_load',{})
   row['completed_cases'].append({'index':reg['index'],'case':reg['run_case'],'variant':reg['variant'],'returncode':actual['returncode'],'status':summary.get('status'),'seconds':fee['charged_seconds'],'positive_optimizer_steps':summary.get('positive_optimizer_steps'),'unique_PPO_trained_decisions':summary.get('unique_PPO_trained_decisions'),'coverage':load.get('coverage'),'maximum_inventory_gap_seconds':load.get('maximum_gap_seconds')})
 if progress['phase']=='FIXED_NEW_B4' and regs and len(row['completed_cases'])<len(regs) and '--remote' in sys.argv and not (p/'FINAL_COST_LEDGER.json').exists():
  case=regs[-1]['run_case'];assert re.fullmatch(r'framework-v8-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',case)
  result=subprocess.run([sys.executable,'-B',str(p/'observe_idle_job.py'),case],capture_output=True,text=True,timeout=40)
  row.update(case=case,variant=regs[-1]['variant'])
  if result.returncode:row['readonly_observation_error']=result.stderr[-1000:]
  else:
   actual=json.loads(result.stdout);row.update(unit=actual.get('properties'),GPU=actual.get('GPU_index'),latest=actual.get('latest_durable_point'),progress=actual.get('engineering-progress.json'),full_update=actual.get('full-update.json'),parity=actual.get('parity_scalars'),load=actual.get('live_complete_inventory'),load_age=actual.get('live_inventory_age_seconds'),owned_RSS_peak=actual.get('owned_RSS_peak'),cadence=actual.get('recent_durable_cadence'),cold0=actual.get('cold-0.json'),cold1=actual.get('cold-1.json'))
   if actual.get('stderr_tail'):row['stderr_tail']=actual['stderr_tail'][-1200:]
 if not (p/'FINAL_COST_LEDGER.json').exists():(p/'WATCH_LAST_SNAPSHOT.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
 display=dict(row)
 if display.get('load'):display['load']={k:display['load'][k] for k in ('foreign_process_count','owned_GPU_MiB','physical_free_MiB','sample_index')}
 if display.get('cadence'):display['recent_max_gap_seconds']=max((x.get('reliable_commit_gap_seconds') or 0 for x in display.pop('cadence')))
 for key in ('cold0','cold1'):
  if isinstance(display.get(key),dict):display[key]={k:v for k,v in display[key].items() if isinstance(v,(int,float,bool,str))}
 if display.get('parity'):display['parity']={k:display['parity'][k] for k in ('complete','real_decisions','conditional_steps','selected_logp_max_abs','value_max_abs','tolerance')}
 print(json.dumps(display),flush=True)
if __name__=='__main__':main()
