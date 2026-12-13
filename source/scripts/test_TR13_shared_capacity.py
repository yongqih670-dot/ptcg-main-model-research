"""Admission/pressure and legacy isolation checks for the new resource rule."""
import copy
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.shared_capacity import PROFILE,decide,choose_capacity_gpu
from ptcg_lab.training_control import publish_resource_control,TrainingControl,ControlledTrainingStop
from ptcg_lab.io import atomic_json,utcnow

ROOT=Path(__file__).resolve().parents[1]
gpu={'foreign_compute_pids_observed':[12345],'memory_free_MiB':12000,'memory_total_MiB':24000,
     'own_service_process_gpu_memory_mib':600}
host={'available_RAM_bytes':32*2**30,'logical_CPU':32,'load_average_1m':10}
row=decide(gpu,host,PROFILE)
assert row['command']=='run' and row['GPU_co_tenant_mode'] and row['GPU_budget_MiB']==10240
assert [decide(gpu,{**host,'load_average_1m':x},PROFILE)['CPU_quota_cores'] for x in [10,28,31]]==[4,2,1]
assert decide({**gpu,'memory_free_MiB':3000},host,PROFILE)['command']=='pause'
assert decide(gpu,{**host,'available_RAM_bytes':2**30},PROFILE)['command']=='pause'
assert decide({'monitoring_unavailable':'lost'},host,PROFILE)['command']=='pause'
assert choose_capacity_gpu(['0,other,0,24000,0','7,valid,10000,14000,99'],PROFILE)[0]=='7'
assert choose_capacity_gpu(['3,other,0,24000,0','7,valid,22000,2000,99'],PROFILE) is None
(ROOT/'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='TR13-resource-',dir=ROOT/'tmp') as folder:
    base=Path(folder);job=base/'owned-run';job.mkdir()
    assert job.resolve().is_relative_to((ROOT/'tmp').resolve())
    assert publish_resource_control(job,job.name,1,gpu)['command']=='pause' # old tickets remain strict
    atomic_json(job/'resource-training-control.json',{'run_id':job.name,'lease_epoch':1,'sequence':1,
        'command':'run','reason':'test control'})
    atomic_json(job/'manual-training-control.json',{'run_id':job.name,'lease_epoch':1,'sequence':0,
        'command':'stop','reason':'direct user stop'})
    import time
    control=TrainingControl(job,job.name,1,time.time()+1000,lambda *a,**k:None)
    try:control.wait(gpu_required=False)
    except ControlledTrainingStop:pass
    else:raise AssertionError('Manual stop lost priority')
print('PASS: co-tenant continuation, CPU4/2/1 pressure, memory/telemetry stops, GPU scope, legacy isolation, manual stop')
