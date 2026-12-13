"""Derive an acceptance-reuse candidate from already accepted original bytes."""
from pathlib import Path
import io
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.tr13_acceptance_reuse import AUTH,scientific_sources,format_signature,canonical_hash
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030'
start=time.monotonic();state=read_json(ROOT/'research/autonomy/state.json');phase=state['forward_phases']['TR13']
zero=ROOT/'runs'/phase['native_zero_run_id'];manifest=read_json(zero/'remote-training-manifest.json')
initial_source=read_json(zero/'remote-source.json');sources=scientific_sources(ROOT)
assert all(initial_source.get(k)==v for k,v in sources.items())
index=read_json(zero/'remote-results/recovery-v2.json');point=index['points'][-1]
acks={read_json(p)['sha256']:read_json(p) for p in (zero/'online-archive'/zero.name/'acks').glob('*.json')}
def payload(ref):return verify_archive(zero/'online-archive',acks[ref['sha256']],collect=True)
model=torch.load(io.BytesIO(payload(point['model']['object'])),map_location='cpu',weights_only=False)
tail=torch.load(io.BytesIO(payload(point['tail'])),map_location='cpu',weights_only=False);value={**model,**tail}
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
env=read_json(DEST/'reuse-runtime-baseline.json')['runtime_environment']
native=read_json(zero/'metrics.json')
doc={'at':utcnow(),'authority':AUTH,'complete':False,'pending_necessary_item':'First real CUDA partial-PPO interruption proof from the active first scientific run.',
 'recovery_index_schema':3,'latest_only':True,'two_recovery_points_retained':True,'scientific_sources':sources,
 'model_format_sha256':canonical_hash(format_signature(value)),'model_tensors':len(value['model']),'optimizer_states':len(value['optimizer']['state']),
 'runtime_environment_sha256':canonical_hash(env),'runtime_baseline':ref(DEST/'reuse-runtime-baseline.json'),
 'native_engine_files':{k:v['sha256'] for k,v in native['engine']['files'].items()},'training_config':manifest['training_config'],
 'accepted_evidence':{'native_GPU':phase['native_GPU_acceptance'],'initial_full_archive':phase['latest_full_state_audit'],
    'initial_two_cold_points':ref(zero/'remote-results/framework-v2-cold-recovery.json')},
 'source_bundle_inputs':{r['path']:r['sha256'] for r in manifest['file_map']},
 'new_checks':['latest full-state identity/index/bytes/semantic hash','model optimizer RNG and partial-PPO cursor format','new archive bytes and ACKs','resource capacity and budgets'],
 'reused_checks':['native GPU numeric parity','full implementation roundtrip','CPU quota adaptation acceptance','four completed engineering performance cases','partial-PPO interrupted versus uninterrupted equality once its first real CUDA proof passes']}
path=DEST/'reuse-candidate.json';assert not path.exists();atomic_json(path,doc)
atomic_json(DEST/'reuse-candidate-preparation-cost.json',{'at':utcnow(),'actual_seconds':time.monotonic()-start,'only_previously_accepted_bytes_read':True})
print('Pending candidate derived from accepted evidence; no new training or acceptance job. Scientific sources:',len(sources))
