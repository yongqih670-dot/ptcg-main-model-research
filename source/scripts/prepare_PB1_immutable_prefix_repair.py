"""Freeze one necessary prefix-reference repair, retaining every old byte."""
from pathlib import Path
import copy
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Idle sole controller only')
    folder=base/'joint-supervised-003-immutable-prefix-repair'
    folder.mkdir(exist_ok=False)
    for name in ('state.json','latest-continuation.json','PB1-approved-configurations.json'):
        (folder/(name+'.before.bin')).write_bytes((ROOT/'research/autonomy'/name).read_bytes())
    old=base/'PB1-runtime-candidate-006.json'
    prior=read_json(old)
    changed=[]
    for name,digest in prior['runtime_sources'].items():
        if sha256(ROOT/name)!=digest:changed.append(name)
    if changed!=['ptcg_lab/pb1_prepare.py']:raise ValueError('Unreviewed runtime delta: '+repr(changed))
    executed=ROOT/'runs/20261109T211721Z_pb1-joint-supervised-003_b2214c/source/ptcg_lab/pb1_prepare.py'
    if sha256(executed)!=prior['runtime_sources']['ptcg_lab/pb1_prepare.py']:raise ValueError('Executed before bytes differ')
    (folder/'pb1_prepare.before.py').write_bytes(executed.read_bytes())
    (folder/'pb1_prepare.after.py').write_bytes((ROOT/'ptcg_lab/pb1_prepare.py').read_bytes())
    manifest=copy.deepcopy(prior)
    manifest.update(at=utcnow(),prior_unlaunched_or_failed_candidate=ref(old),
        delta='Use the already copied full-hash immutable checkpoint prefix in the initial archive spec. Temporary archive-prefix.json remains outside the allowlist. No objective, source inputs, numerical tolerance, optimizer, capacity, or checkpoint timing changes.',
        CPU_regression='Actual preparation -> native two reliable points -> all complete graph objects queued -> restore; temporary prefix alias still rejected. Seven targeted tests pass.',
        real_GPU_acceptance_still_pending=True)
    manifest['runtime_sources']['ptcg_lab/pb1_prepare.py']=sha256(ROOT/'ptcg_lab/pb1_prepare.py')
    new=base/'PB1-runtime-candidate-007.json'
    if new.exists():raise FileExistsError('New manifest only')
    atomic_json(new,manifest)
    config=read_json(ROOT/'configs/pb1-joint-supervised-gpu-acceptance-003.json')
    config['framework_v3_manifest']=ref(new)
    config['prelaunch_metadata_transport_revision']='Only initial prefix-reference repair; repeat actual full joint GPU/optimizer/cold checks. Reuse unchanged complete raw6 immutable input blobs by original full SHA. No positive engineering state adopted.'
    path=ROOT/'configs/pb1-joint-supervised-gpu-acceptance-004.json'
    if path.exists():raise FileExistsError('Never replace original config')
    atomic_json(path,config)
    registry_path=ROOT/'research/autonomy/PB1-approved-configurations.json'
    registry=read_json(registry_path)
    canonical=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][canonical]={**ref(path),'role':'engineering','disposable_positive_GPU_steps_if_gates_pass':True,
        'only_delta':'immutable prefix reference; old failure and all costs retained'}
    atomic_json(registry_path,registry)
    phase=state['forward_phases']['PB1']
    phase['current_runtime_candidate']=ref(new)
    phase['last_prepared_config']=ref(path)
    state.update(updated_at=utcnow(),last_completed_action='PB1 prefix repair frozen; seven CPU regressions pass; actual GPU gates pending')
    atomic_json(state_path,state)
    receipt={'at':utcnow(),'complete':True,'before':ref(old),'after':ref(new),'config':ref(path),
        'actual_runtime_delta':changed,'original_failed_run':'20261109T211721Z_pb1-joint-supervised-003_b2214c',
        'zero_scientific_updates':True,'no_quota_changes':True,'remaining_original_engineering_raw':1,
        'tests':[ref(ROOT/'tests/test_pb1_initial_archive.py'),ref(ROOT/'tests/test_pb1_capacity_signals.py'),
                 ref(ROOT/'tests/test_pb1_clock_capacity.py'),ref(ROOT/'tests/test_pb1_initialization_metadata.py')]}
    atomic_json(folder/'REPAIR_FROZEN.json',receipt)
    continuation_path=ROOT/'research/autonomy/latest-continuation.json'
    continuation=read_json(continuation_path)
    continuation.update(at=utcnow(),PB1=phase,
        next_action='Execute repaired joint GPU case004 as original engineering raw8; no further engineering raw beyond8 without direct supplement, all science held until actual acceptance')
    atomic_json(continuation_path,continuation)
    print({'config':ref(path),'runtime':ref(new),'only_changed_runtime':changed})


if __name__=='__main__':main()
