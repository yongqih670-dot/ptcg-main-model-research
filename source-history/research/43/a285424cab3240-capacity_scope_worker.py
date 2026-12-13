"""Real owned-root256GiB admission; no large allocation, GPU or optimizer."""
import json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
torch=r.bind('baseline');r.live();r.guard(90)
if r.TICKET['kind']!='CPU' or r.TICKET['GPU_index'] is not None or torch.cuda.is_available() or r.TICKET['maximum_seconds']!=300:raise ValueError('Exact bounded CPU capacity-only role')
from ptcg_lab.fo_v2.durable import Capacity
from ptcg_lab.io import atomic_json
work=r.ROOT/r.TICKET['case'];work.mkdir()
roots=[r.PROJECT,Path('/srv/storage1/project_user/ptcg-hybrid-v3')]
for root in roots:
 if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid():raise ValueError('Owned actual root differs')
 if json.loads((root/'.ptcg-owner.json').read_text())!={'root':str(root),'uid':os.getuid(),'project_id':r.TICKET['project_id']}:raise ValueError('Actual owner marker differs')
if [root.stat().st_dev for root in roots]!=[2113,2048]:raise ValueError('Actual writable/retained mount changed')
# Set by the local builder from the reviewed full B4 forecast, not an estimate
# of new scientific data or an authorization inferred from an idle device.
forecast=20550900320
retained=sum(r.TICKET['initial_capacity_bytes'].values())
old=work/'old240';new=work/'new256';old.mkdir();new.mkdir()
old_cap=Capacity(old,240*2**30,retained_bytes=retained)
try:old_cap.reserve(forecast)
except OSError as e:
 if 'Project capacity' not in str(e):raise
else:raise AssertionError('Original240GiB bound unexpectedly admits full forecast')
cap=Capacity(new,256*2**30,retained_bytes=retained)
token=cap.reserve(forecast)
if cap.reservations[token]!=forecast:raise ValueError('Full actual forecast reservation not registered')
cap.finish(token,0)
if cap.reservations:raise ValueError('Zero-allocation reservation not completely released')
try:cap.reserve(256*2**30-retained+1)
except OSError as e:
 if 'Project capacity' not in str(e):raise
else:raise AssertionError('New256GiB overrun accepted')
low=work/'synthetic-low-free';low.mkdir()
low_cap=Capacity(low,256*2**30,retained_bytes=retained,disk_free=lambda:20*2**30)
try:low_cap.reserve(1)
except OSError as e:
 if 'Physical free-space' not in str(e):raise
else:raise AssertionError('20GiB physical reserve weakened')
checks={'actual_owner_and_mounts':True,'old240_refuses_actual_full_B4_forecast':True,'new256_accepts_actual_full_B4_forecast':True,'new256_overrun_refused':True,'synthetic_low_free_fixture_refused':True,'no_large_file_allocation':True,'original_sources_and_HDD1_readonly':True,'no_GPU_or_optimizer':True}
atomic_json(work/'capacity-scope-ready.json',{'checks':checks,'forecast_bytes':forecast,'actual_initial_total_bytes':retained,'actual_projected_GiB':(retained+forecast)/2**30,'root_devices':[root.stat().st_dev for root in roots],'unit':r.TICKET['unit'],'invocation':os.environ['INVOCATION_ID'],'science_credit':0})
# A finite live interval supports an actual wrong-manifest fence rejection;
# the unit subsequently exits normally without changing another service.
for _ in range(60):r.guard(20);time.sleep(1)
r.write_summary({'status':'PASS','scope':'ACTUAL_256GIB_CAPACITY_DIFFERENCE_CPU_ONLY','checks':checks,'forecast_bytes':forecast,'actual_initial_total_bytes':retained,'actual_projected_GiB':(retained+forecast)/2**30,'new_GPU_jobs':0,'new_optimizer_steps':0,'science_credit':0})
