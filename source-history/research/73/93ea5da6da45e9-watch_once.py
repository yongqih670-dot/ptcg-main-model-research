"""One bounded read-only observation, with compact output and full originals."""
import contextlib,hashlib,io,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read
import observe_job as observer
regs=sorted((ROOT/'reports').glob('benchmark-registration-*.json'))
if regs:case=read(regs[-1])['run_case']
elif (ROOT/'reports/SINGLE_REGISTRATION.json').exists():case=read(ROOT/'reports/SINGLE_REGISTRATION.json')['run_case']
else:
 print(json.dumps({'phase':'BEFORE_GPU_REGISTRATION','GPU_jobs':0}));raise SystemExit(0)
if not (ROOT/'reports'/('job-'+case)/'REQUEST.json').exists():
 print(json.dumps({'phase':'LOCAL_PACKET_PREPARATION','case':case,'no_remote_request_file_yet':True}));raise SystemExit(0)
addition="""rows['observed_monotonic']=time.monotonic()
for filename in ('shared-load-latest.json','watchdog-failure.json'):
 extra=root/'packet'/filename
 if extra.exists():
  assert extra.stat().st_size<1024*1024
  rows[filename]=json.loads(extra.read_text())
"""
assert observer.CODE.count('print(json.dumps(rows))')==1
observer.CODE=observer.CODE.replace("ticket=json.loads((root/'ticket.json').read_text());","if not (root/'ticket.json').exists():\n print(json.dumps({'case':case,'phase':'REMOTE_INPUT_PREPARATION_TICKET_NOT_CREATED','server_files_written_by_observer':0}));sys.exit(0)\nticket=json.loads((root/'ticket.json').read_text());")
observer.CODE=observer.CODE.replace('print(json.dumps(rows))',addition+'print(json.dumps(rows))')
extra="""
extra=work/'TR17-selfplay-snapshot-audit.json'
if extra.exists():
 assert extra.stat().st_size<1024*1024
 audit=json.loads(extra.read_text());rows['snapshot_publication']={k:audit.get(k) for k in ('opponent_fixed_for_whole_BO3','refresh_only_after_complete_PPO_commit')}
 rows['snapshot_publication']['last_event']=audit.get('events',[None])[-1]
"""
observer.CODE=observer.CODE.replace('print(json.dumps(rows))',extra+'print(json.dumps(rows))')
code_sha=hashlib.sha256(observer.CODE.encode()).hexdigest()
sys.argv=[str(ROOT/'observe_job.py'),case]
capture=io.StringIO()
with contextlib.redirect_stdout(capture):observer.main()
data=json.loads(capture.getvalue());result={k:data[k] for k in ['case','phase','unit','properties','deadline_seconds_left','latest_durable_point','durable_publication_high_water_seconds','parity_scalars','engineering-progress.json','watchdog-terminal','owned_RSS_peak','stderr_tail','watchdog-failure.json','snapshot_publication','full-update.json'] if k in data}
ack=data.get('reliable-ACK.json')
if ack:
 result['reliable_ACK_generation']=ack['generation'];result['last_complete_ACK_age_seconds']=data['observed_monotonic']-ack['completed_monotonic']
result['cold_points']=[{k:data['cold-'+str(i)+'.json'][k] for k in ['point','status','next_step_max_error','all_RNG_exact']} for i in (0,1) if 'cold-'+str(i)+'.json' in data]
sensor=data.get('shared-load-latest.json')
if sensor:result['live_GPU_inventory']={k:sensor.get(k) for k in ['supported','observed_unix','foreign_process_count','owned_GPU_MiB']}
result['readonly_observer_code_sha256']=code_sha
print(json.dumps(result))
