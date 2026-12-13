"""Read-only completion and live-resource review; never starts a job."""
from pathlib import Path
import ast
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command


def main():
    began = time.monotonic()
    state_path = ROOT / 'research/autonomy/state.json'
    original_state = sha256(state_path)
    state = read_json(state_path)
    phase = state['forward_phases']['TR15']
    assert state.get('active_run_id') is None and state.get('active_job') is None
    assert phase['status'] == 'complete'
    checked = {}
    for key in ('result', 'latest_full_state_audit', 'latest_archive_catalog', 'native_GPU_acceptance'):
        ref = phase[key]
        assert sha256(ROOT / ref['path']) == ref['sha256'], key
        checked[key] = ref
    audit = read_json(ROOT / phase['latest_full_state_audit']['path'])
    assert audit['complete'] and audit['two_recovery_points_retained']
    assert audit['all_full_original_hashes_verified'] and audit['local_and_server_full_recovery_verified']
    assert audit['latest_pending_decisions'] == 0 and audit['actual_unique'] == 407152
    prep = ROOT / 'research/autonomy/preparations/TR16-volume-600000-20261102'
    manifest = read_json(prep / 'MANIFEST.json')
    for name, ref in manifest['files'].items():
        assert sha256(prep / name) == ref['sha256'], name
    receipt = read_json(prep / 'FINAL_PREPARATION_RECEIPT.json')
    sources = receipt['unchanged_accepted_science_and_runtime_source_hashes']
    for name, digest in sources.items():
        assert sha256(ROOT / name) == digest, name
    run_id = phase['latest_full_state_source']
    cfg = read_json(ROOT / 'runs' / run_id / 'config.json')
    params = {'run_id': run_id, 'index_sha256': audit['source_v2_index_sha256']}
    remote = r'''
import os,json,hashlib,subprocess,shutil,signal
from pathlib import Path
signal.alarm(55)
p=PARAMETERS
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert r.resolve()==r and not r.is_symlink() and r.stat().st_uid==os.getuid()==1005
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
assert old.resolve()==old and not old.is_symlink()
def run(args):
 v=subprocess.run(args,capture_output=True,text=True,timeout=12)
 assert v.returncode==0,(args,v.stderr)
 return v.stdout.strip()
def service(unit):
 return dict(line.split('=',1) for line in run(['systemctl','--user','show',unit,'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','ControlGroup']).splitlines() if '=' in line)
job=r/'jobs'/p['run_id'];identity=json.loads((job/'identity.json').read_text());s=service(identity['unit'])
assert s['InvocationID']==identity['invocation_id'] and s['ExecMainStartTimestampMonotonic']==identity['start_monotonic']
assert s['ActiveState'] in ('inactive','failed') or (s['ActiveState']=='active' and s['SubState']=='exited')
group=s.get('ControlGroup')
if group:
 g=Path('/sys/fs/cgroup')/group.lstrip('/')
 assert not g.exists() or not (g/'cgroup.procs').read_text().strip()
raw=(job/'recovery-v2.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==p['index_sha256']
index=json.loads(raw);assert len(index['points'])>=2
lease=json.loads((r/'control/lease.json').read_text()) if (r/'control/lease.json').exists() else None
ls=service(lease['unit']) if lease else None
def size(base):
 return sum((Path(d)/n).lstat().st_size for d,_,names in os.walk(base,followlinks=False) for n in names)
print(json.dumps({'readonly':True,'uid':os.getuid(),'canonical_root':str(r),'mount':run(['findmnt','-T',str(r),'-n','-o','TARGET,SOURCE,FSTYPE']),
 'project_logical_bytes':{str(r):size(r),str(old):size(old)},'physical_free_bytes':shutil.disk_usage(r).free,
 'scientific_service_identity':identity,'scientific_service_terminal_verified':True,'service':s,'lease':lease,'lease_service':ls,
 'recovery_index_sha256':p['index_sha256'],'recovery_points':[{'generation':x['generation'],'cursor':x['cursor']} for x in index['points']],
 'GPU':run(['nvidia-smi','--query-gpu=index,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'])}))
'''.replace('PARAMETERS', repr(params))
    response = subprocess.run(ssh_command(cfg), input=remote, text=True, capture_output=True, timeout=65)
    if response.returncode:
        raise RuntimeError(response.stderr[-3000:])
    server = json.loads(response.stdout)
    tree = ast.parse((ROOT / 'scripts/run_experiment.py').read_text(encoding='utf-8-sig'))
    fn = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == 'artifact_gib')
    env = {'ROOT': ROOT, 'os': os, 'stat': stat, 'Path': Path}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), 'existing_artifact_counter', 'exec'), env)
    assert sha256(state_path) == original_state, 'Concurrent controller mutation'
    report = {'at': utcnow(), 'readonly_review': True, 'phase': 'TR15', 'status': phase['status'],
              'scientific_training_started': phase['scientific_training_started'],
              'training_target_reached': phase['training_target_reached'], 'actual_unique': phase['actual_unique'],
              'actual_additional_unique': phase['actual_additional_unique'], 'active_run_id': None,
              'verified_references': checked, 'server': server, 'budget_used': state['budget_used'],
              'local_project_GiB': env['artifact_gib'](), 'local_physical_free_GiB': shutil.disk_usage(ROOT).free / 2**30,
              'prepared_TR16_manifest_verified_files': len(manifest['files']), 'unchanged_accepted_sources': len(sources),
              'TR16_new_stage_not_activated': 'TR16' not in state['forward_phases'],
              'inspection_wall_seconds': time.monotonic() - began}
    dest = ROOT / 'research/autonomy/activations/TR15-selfplay-100000-20261101/current-review-20261102.json'
    atomic_json(dest, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
