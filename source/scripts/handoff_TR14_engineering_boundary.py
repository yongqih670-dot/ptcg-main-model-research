"""Finite non-compute interlock: finish current warm/cold case, then yield."""
from pathlib import Path
import sys,time,psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
V=ROOT/'research/framework_optimization/v3_tr13';D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
owner=read_json(V/'reports/owner.json');assert (owner['pid'],owner['created'])==(57668,1793440060.053422)
assert psutil.Process(owner['pid']).create_time()==owner['created']
authority=read_json(D/'authority-reference.json');started=time.monotonic();stop_written=False
atomic_json(D/'engineering-boundary-handoff-request.json',{'at':utcnow(),'authority':authority,'owner_identity':{k:owner[k] for k in ['pid','created','stage']},
 'boundary':'Current D-baseline-0-r2 warm and fresh cold job terminal; preserve original work and prevent subsequent case. No protocol or active worker code edits.',
 'finite_seconds_max':4200,'no_training_started_by_this_helper':True})
while time.monotonic()-started<4200:
    current=read_json(V/'reports/owner.json')
    assert (current['pid'],current['created'])==(owner['pid'],owner['created'])
    cold=V/'reports/D-baseline-0-r2-replay-cold-process.json'
    boundary=cold.exists() and read_json(cold).get('status')=='terminal'
    if boundary or current['phase']=='terminal':
        stop=V/'STOP'
        if not stop.exists():
            atomic_json(stop,{'at':utcnow(),'reason':'TR14_single_heavy_job_handoff_after_terminal_case_boundary','authority':authority,
                'owner_pid':owner['pid'],'owner_created':owner['created'],'original_full_states_and_evidence_retained':True})
            stop_written=True
        try:
            p=psutil.Process(owner['pid']);alive=p.create_time()==owner['created'] and p.is_running()
        except psutil.NoSuchProcess:alive=False
        if current['phase']=='terminal' and not alive:
            atomic_json(D/'ENGINEERING_HEAVY_JOB_YIELDED.json',{'at':utcnow(),'authority':authority,'prior_owner':{k:owner[k] for k in ['pid','created']},
                'warm_receipt':str((V/'reports/D-baseline-0-r2-perf-process.json').relative_to(ROOT)),'cold_receipt':str(cold.relative_to(ROOT)) if cold.exists() else None,
                'all_owned_controller_processes_terminal':True,'engineering_STOP_preserved':True,'protocol_and_case_limits_unchanged':True,
                'no_training_started':True,'helper_wall_seconds':time.monotonic()-started})
            print('Current engineering owner terminal; exclusive heavy-job handoff complete',flush=True);break
    time.sleep(1)
else:raise TimeoutError('Finite boundary wait ended; no training launch allowed without terminal proof')
