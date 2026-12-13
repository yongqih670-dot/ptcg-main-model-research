"""Forward correction for a guard-invalid protocol; preserves its original bytes."""
import hashlib,json,shutil,time
from pathlib import Path
V3=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    history=V3/'repairs/D-cadence-01';prior=history/'PERFORMANCE_PROTOCOL.json';path=V3/'reports/PERFORMANCE_PROTOCOL.json'
    diagnosis=read(history/'DIAGNOSIS.json')
    if read(V3/'reports/owner.json')['phase']!='terminal':raise ValueError('Owner must be terminal before refreeze')
    if sha(path)!=diagnosis['original_protocol_sha256'] or sha(prior)!=sha(path):raise ValueError('Prior protocol bytes differ')
    if not read(V3/'retained/D-baseline-0.json')['full_archive_verified']:raise ValueError('Failed case retention first')
    if not read(V3/'reports/D-baseline-0-replay-cold.json')['passed']:raise ValueError('Failed case two-point cold gate first')
    protocol=read(prior)
    for case in protocol['order'][1:]:
        if (V3/'reports'/f"{case['label']}-perf-process.json").exists():raise ValueError('No candidate or second result may precede cadence correction')
    for name,digest in [('INPUTS.json',protocol['inputs_sha256']),('framework-v3-manifest.json',protocol['candidate_manifest_sha256']),('QUALIFICATION.json',protocol['correctness_sha256'])]:
        if sha(V3/'reports'/name)!=digest:raise ValueError('Original input, profile or qualification changed')
    protocol.update(frozen_at=time.time(),protocol_revision=2,supersedes_invalid_protocol_sha256=sha(prior),invalid_attempt_receipt='repairs/D-cadence-01/DIAGNOSIS.json',
        correction_scope='Equal initial checkpoint schedule only; no completed D performance result existed; failed zero-update attempt and all costs retained. No change to scientific input, candidate switches, PPO, threshold or repeat count.',
        order=[dict(label=f'D-{variant}-{repeat}-r2',variant=variant) for variant,repeat in [('baseline',0),('candidate',0),('candidate',1),('baseline',1)]],
        ingest_checkpoint_BO3=[2,4,8,16,24,32,40,48],
        checkpoint_schedule='At whole BO3 counts2,4,8,16,24,32,40,48; mandatory pre-PPO save, first successful optimizer step, twice after committed update. Equal both arms.',
        warm_job_maximum_seconds=4800,deadline_scope='Fresh finite jobs only, within existing4800s engineering scope; no signed prior deadline extended',
        benchmarks={p.relative_to(V3).as_posix():sha(p) for p in (V3/'benchmarks').glob('*.py')})
    snapshot=V3/'source-snapshots/performance-freeze-r2'
    if snapshot.exists():raise ValueError('No re-freezing an existing revision')
    for relative in protocol['benchmarks']:
        target=snapshot/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(V3/relative,target)
    path.write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    (snapshot/'PERFORMANCE_PROTOCOL.json').write_bytes(path.read_bytes())
    print('Forward protocol r2 frozen: '+sha(path))
if __name__=='__main__':main()
