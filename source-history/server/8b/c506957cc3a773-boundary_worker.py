
import argparse,json,os,pathlib,signal,subprocess,sys,time
p=argparse.ArgumentParser();p.add_argument('--ticket',required=True);a=p.parse_args()
t=json.loads(pathlib.Path(a.ticket).read_text());job=pathlib.Path(t['job_directory'])
if t['kind']!='supervisor_audit' or t['run_id']!=os.environ['PTCG_JOB_RUN_ID']:raise RuntimeError('Audit ticket differs')
signal.signal(signal.SIGTERM,signal.SIG_IGN)
child=subprocess.Popen([sys.executable,'-B','-c','import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);time.sleep(180)'])
def ticks(pid):return pathlib.Path('/proc').joinpath(str(pid),'stat').read_text().rsplit(')',1)[1].split()[19]
record={'run_id':t['run_id'],'lease_epoch':t['lease_epoch'],'parent_pid':os.getpid(),'parent_start_ticks':ticks(os.getpid()),'child_pid':child.pid,'child_start_ticks':ticks(child.pid),'status':'synthetic_recovery_marker_not_PPO_checkpoint'}
tmp=job/'checkpoint.tmp'
with tmp.open('w') as f:json.dump(record,f);f.flush();os.fsync(f.fileno())
tmp.replace(job/'checkpoint.json')
while True:time.sleep(.2)
