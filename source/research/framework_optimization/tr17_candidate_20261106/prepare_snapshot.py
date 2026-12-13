"""One-time, small, hash-bound source extraction. No model/archive data reads."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[2]
RUN = '20261106T023603Z_tr17-b-science-006_fd494d'
ACT = PROJECT / 'research/autonomy/activations/TR17-full-scheme-AB-20261104'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

def main():
    runtime = ACT/'TR17-runtime-57414355641940788510.json'
    assert sha(runtime) == '49b6916e84481e9283693598b4028ffd015a3be2a2c509cdd9ff0de16d53bc69'
    accepted = json.loads(runtime.read_text('utf-8-sig'))['runtime_sources']
    source = PROJECT/'runs'/RUN/'source'
    remote = json.loads((source.parent/'remote-source.json').read_text('utf-8-sig'))
    assert all(remote.get(k) == v for k,v in accepted.items())
    local = json.loads((source.parent/'source-manifest.json').read_text('utf-8-sig'))
    seeds = ['tr17_rl_core','tr17_transaction','tr17_policy_extensions','tr17_reference_core',
             'tr17_fp32_norm','tr17_checkpoint_reserve','tr17_live_clock','tr17_clock_health',
             'tr17_transport','tr17_outbox','tr17_framework','active_clock', 'framework_v2_checkpoint_cadence']
    wanted = {'ptcg_lab/__init__.py'}
    pending = ['ptcg_lab/'+name+'.py' for name in seeds]
    # Only import-time dependency closure; training driver is retained for patch
    # generation, not imported or executed by local fixtures.
    while pending:
        name = pending.pop()
        if name in wanted: continue
        wanted.add(name)
        tree=ast.parse((source/name).read_text('utf-8-sig'))
        for node in tree.body:
            if isinstance(node,ast.ImportFrom) and node.level:
                parent=Path(name).parent
                for _ in range(node.level-1):parent=parent.parent
                if node.module:
                    dep=parent / (node.module.replace('.','/')+'.py')
                    if (source/dep).is_file():pending.append(dep.as_posix())
                else:
                    for alias in node.names:
                        dep=parent/(alias.name+'.py')
                        if (source/dep).is_file():pending.append(dep.as_posix())
    wanted.add('ptcg_lab/tr17_train.py')
    records=[]
    for name in sorted(wanted):
        path=source/name; digest=sha(path)
        assert digest == local.get(name.replace('/','\\'),local.get(name)), name
        if name in accepted: assert digest == accepted[name], name
        for variant in ('baseline','candidate'):
            target=ROOT/variant/name;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():raise RuntimeError('Snapshot already exists; do not overwrite candidate')
            target.write_bytes(path.read_bytes())
        working=PROJECT/name
        records.append({'path':name,'snapshot_sha256':digest,'bytes':path.stat().st_size,
                        'working_sha256':sha(working),'drift':sha(working)!=digest,
                        'runtime_bound':name in accepted})
    evidence=[]
    for relative in [
        'science-b002-recovery-20261105/TR17_FORWARD_REFERENCE_CORE_REPAIR_ACCEPTED.json',
        'science-a001-recovery-20261105/TR17_FORWARD_CHECKPOINT_REPAIR_ACCEPTED.json',
        'science-a002-recovery-20261105/TR17_FORWARD_LIVE_CLOCK_REPAIR_ACCEPTED.json',
        'science-b004-recovery-20261106/MANAGED_EXECUTION_DIFFERENCE_ACCEPTED-007.json']:
        p=ACT/relative
        evidence.append({'path':p.relative_to(PROJECT).as_posix(),'sha256':sha(p)})
    write(ROOT/'SOURCE_AUDIT.json',{'schema':1,'run':RUN,'source_directory':str(source),
        'runtime':{'path':str(runtime),'sha256':sha(runtime)},
        'remote_source_sha256':sha(source.parent/'remote-source.json'),
        'run_source_manifest_sha256':sha(source.parent/'source-manifest.json'),
        'runtime_all_remote_hashes_match':True,'files':records,'repair_evidence':evidence,
        'production_imports_allowed_in_local_tests':False,
        'scope':'Minimal import closure plus unexecuted driver; source bytes copied, no hardlinks; no scientific payload reads.',
        'drift_recheck_required_before_future_acceptance':True})
    print(json.dumps({'files_per_variant':len(records),'bytes_per_variant':sum(r['bytes'] for r in records),'drift':[r['path'] for r in records if r['drift']]}))

if __name__=='__main__': main()
