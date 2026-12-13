"""Finite measured RAM re-admission for the one zero-step fixture failure."""
import hashlib,json,sys,time
from pathlib import Path
import psutil
V2=Path(__file__).resolve().parents[1];sys.path.insert(0,str(V2/'source'))
from fo_v2.durable import atomic_json,read,full_hash,exclusive

def main():
    report=V2/'reports';receipt=report/'worker-baseline4-1-attempt1.json';trace=report/'worker-baseline4-1-attempt1.txt'
    if read(report/'pilot-owner.json')['phase']!='terminal' or read(receipt)['returncode']!=1:raise ValueError('Original failure is not terminal')
    if (report/'pipeline-baseline4-1.json').exists():raise ValueError('No retry of a completed fixture')
    text=trace.read_text(encoding='utf-8')
    if 'MemoryError: System RAM reserve' not in text or "phase('initial_recovery'" not in text:raise ValueError('Not the diagnosed pre-PPO resource failure')
    samples=[];path=report/'RAM_READMISSION.json'
    for i in range(6):
        free=psutil.virtual_memory().available/2**30;samples.append(dict(at=time.time(),available_GiB=free));atomic_json(path,dict(samples=samples))
        if free<11:raise MemoryError('Wait for actual RAM with unchanged worker headroom')
        if i<5:time.sleep(10)
    m=dict(at=time.time(),status='resource_restored',kind='zero_update_system_RAM_guard',optimizer_steps=0,
        scientific_credit=0,prior_failure_seconds=read(receipt)['seconds'],prior_receipt_sha256=full_hash(receipt)[0],
        failure_trace_path=str(trace.relative_to(V2)).replace('\\','/'),failure_trace_sha256=full_hash(trace)[0],
        observations_path=str(path.relative_to(V2)).replace('\\','/'),observations_sha256=full_hash(path)[0],
        measurement_identity_sha256=hashlib.sha256(json.dumps(read(report/'RESUME_IDENTITY.json'),sort_keys=True).encode()).hexdigest(),
        diagnosis='System-wide RAM pressure; exception in initial recovery before replay/PPO. No live process or scientific checkpoint to continue. Preserve attempt and retry only missing fixed engineering comparison; compute/PPO/input/8GiB runtime threshold unchanged.')
    (report/'mitigations').mkdir(exist_ok=True);atomic_json(report/'mitigations/baseline4-1.json',m);print(json.dumps(m))
if __name__=='__main__':
    with exclusive(V2/'pilot.lock'):main()
