"""CPU-only actual Linux IPC/slow-disk/failure checks in one bounded own unit."""
import copy,errno,json,os,signal,sys,threading,time
from pathlib import Path
job=Path(sys.argv[1]).resolve();sys.path.insert(0,str(job/'control'))
from ptcg_lab.io import read_json,atomic_json
from ptcg_lab.active_clock import ServiceClock,remaining_from_record
from ptcg_lab.tr17_clock_health import SPEC
from ptcg_lab.tr17_live_clock import LiveClock,read_live_record,POINTER,TOTAL,HEADER

ticket=read_json(job/'ticket.json');run=job.name;epoch=ticket['lease_epoch']
os.environ['PTCG_JOB_RUN_ID']=run;os.environ['PTCG_JOB_LEASE_EPOCH']=str(epoch)
now=time.time();scope={'spec':__import__('ptcg_lab.active_clock',fromlist=['SPEC']).SPEC,
 'execution_limit_seconds':240,'job_started_unix':now,'hard_deadline_unix':now+600,'hard_window_seconds':600,'startup_wait_seconds':0}
notifications=[];clock=ServiceClock(job,run,epoch,scope,notifier=notifications.append,health_publication=SPEC)
publisher=clock.health_publisher;original=publisher._disk_publish;blocked=threading.Event();release=threading.Event()
def slow_disk(data):
 if not blocked.is_set():
  blocked.set()
  if not release.wait(100):raise TimeoutError('Finite injected disk stall exhausted')
 original(data)
publisher._disk_publish=slow_disk
began=time.monotonic();clock.start();assert blocked.wait(5)
maximum_age=0.;reads=0;first_remaining=remaining_from_record(job,run,epoch)
while time.monotonic()-began<45:
 row=read_live_record(job,run,epoch);age=time.monotonic()-row['observed_monotonic'];maximum_age=max(maximum_age,age)
 assert 0<=age<=30 and row['verified_wait_seconds']==0
 assert remaining_from_record(job,run,epoch)>0
 reads+=1;time.sleep(.5)
elapsed=time.monotonic()-began;last_remaining=remaining_from_record(job,run,epoch)
assert first_remaining-last_remaining>=40 and elapsed>=45
release.set();clock.close()
assert read_json(job/'active-clock-server.json')['verified_wait_seconds']==0
saved=read_live_record(job,run,epoch)
def publish(row):publisher.live.publish((json.dumps(row,allow_nan=False,separators=(',',':'))+'\n').encode())
stale=copy.deepcopy(saved);stale['observed_monotonic']=time.monotonic()-31.8;publish(stale)
try:remaining_from_record(job,run,epoch);raise AssertionError('Stale31.8seconds accepted')
except RuntimeError as exc:assert 'stale' in str(exc)
future=copy.deepcopy(saved);future['observed_monotonic']=time.monotonic()+1;publish(future)
try:remaining_from_record(job,run,epoch);raise AssertionError('Future sample accepted')
except RuntimeError as exc:assert 'stale' in str(exc)
failed=copy.deepcopy(saved);failed.update(failure='injected',observed_monotonic=time.monotonic());publish(failed)
try:remaining_from_record(job,run,epoch);raise AssertionError('Failed clock accepted')
except RuntimeError as exc:assert 'health' in str(exc)
try:publish(dict(saved,lease_epoch=epoch+1));raise AssertionError('Foreign epoch accepted')
except ValueError:pass
try:os.ftruncate(publisher.live.fd,TOTAL+1);raise AssertionError('Fixed clock grew')
except OSError:pass
fresh=copy.deepcopy(saved);fresh['observed_monotonic']=time.monotonic();publish(fresh)
os.pwrite(publisher.live.fd,b'X',HEADER.size)
try:read_live_record(job,run,epoch);raise AssertionError('Corrupt payload accepted')
except ValueError:pass
publish(fresh)
child_job=job/'producer-death';child_job.mkdir();child_ticket=dict(ticket,run_id=child_job.name,job_directory=str(child_job))
atomic_json(child_job/'ticket.json',child_ticket)
reader,writer=os.pipe();pid=os.fork()
if pid==0:
 os.close(reader)
 live=LiveClock(child_job,child_job.name,epoch)
 live.publish(json.dumps(dict(fresh,run_id=child_job.name,observed_monotonic=time.monotonic())).encode())
 os.write(writer,b'1');os.close(writer)
 time.sleep(60);os._exit(0)
os.close(writer)
try:
 assert os.read(reader,1)==b'1';read_live_record(child_job,child_job.name,epoch)
finally:
 os.close(reader);os.kill(pid,signal.SIGTERM);os.waitpid(pid,0)
try:read_live_record(child_job,child_job.name,epoch);raise AssertionError('Dead producer accepted')
except (FileNotFoundError,ProcessLookupError,OSError,ValueError):pass
binding=read_json(job/POINTER);binding['lease_epoch']+=1;atomic_json(job/POINTER,binding)
try:read_live_record(job,run,epoch);raise AssertionError('Replaced producer binding accepted')
except ValueError:pass
assert 'torch' not in sys.modules
report={'complete':True,'CPU_only':True,'scientific_optimizer_steps':0,'GPU_used':False,
 'actual_injected_durable_stall_seconds':elapsed,'live_clock_reads_during_stall':reads,'maximum_live_age_seconds':maximum_age,
 'productive_time_charged_during_stall_seconds':first_remaining-last_remaining,'verified_wait_seconds':0,
 'original30second_stale_gate_preserved':True,'future_and_failure_records_rejected':True,
 'foreign_epoch_corruption_binding_replacement_and_producer_death_rejected':True,'fixed_size_seals_verified':True,
 'final_durable_snapshot_flushed':True,'anonymous_descriptor_bytes':TOTAL,'no_shared_filesystem_path':True,
 'cgroup':Path('/proc/self/cgroup').read_text(),'CPU_max':Path('/sys/fs/cgroup'+Path('/proc/self/cgroup').read_text().split('::',1)[1].strip()+'/cpu.max').read_text(),
 'notifications':notifications}
atomic_json(job/'clock-difference-result.json',report);print(json.dumps(report),flush=True)
