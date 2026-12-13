"""Controller-owned read-only review of the delivered v2 and current state."""
from pathlib import Path
import ast,hashlib,json,os,psutil,sys,zipfile
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
OUT.mkdir(exist_ok=True)
V2=ROOT/'research/framework_optimization/v2'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
inventory=read(V2/'reports/DELIVERY_INVENTORY.json')['files']
for name,row in inventory.items():
    p=V2/name
    assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],name
baseline=read(V2/'baseline/manifest.json')
drift=[]
for name,row in baseline['baseline'].items():
    p=ROOT/name
    if sha(p)!=row['sha256']:drift.append(name)
assert not drift,drift
manifest=read(V2/'reports/CANDIDATE_MANIFEST.json')
for name,digest in manifest['source_files'].items():assert sha(ROOT/name)==digest,name
for name,digest in manifest['integration_targets'].items():
    p=V2/'patches/route'/name
    assert sha(p)==digest,name
    compile(p.read_bytes(),name,'exec')
assert not (set(manifest['source_files'])&set(manifest['integration_targets']))
state=read(ROOT/'research/autonomy/state.json')
assert state['active_job'] is None and state['active_run_id'] is None
assert state['status']=='stopped_by_user' and state['forward_phases']['TR12']['no_further_training']
assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
processes=[]
for p in psutil.process_iter(['pid','name','cmdline','create_time']):
    if p.pid==os.getpid():continue
    try:
        args=p.info['cmdline'] or []
        if (p.info['name'] or '').lower() in ('python.exe','pythonw.exe') and any(
            x.replace('\\','/').endswith(('/run_experiment.py','/run_local.py','/execute_science.py')) for x in args):
            processes.append({'pid':p.pid,'created':p.info['create_time'],'entrypoints':[x for x in args if x.endswith('.py')]})
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
assert not processes,processes
snapshot={name:sha(ROOT/name) for name in ['AGENTS.md','research/autonomy/CURRENT_GOAL.md',
    'research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json',
    'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json','research/autonomy/TR12-result.json',
    'experiments/local_modeling_20261029/LM02_fieldwise/reports/DELIVERY_MANIFEST.json']}
with zipfile.ZipFile(V2/'framework-v2-handoff.zip') as z:
    zip_names=[x for x in z.namelist() if not x.endswith('/')]
    assert len(zip_names)==len(set(zip_names))
proof={'delivered_files_verified':len(inventory),'delivered_inventory_sha256':sha(V2/'reports/DELIVERY_INVENTORY.json'),
    'handoff_zip_sha256':sha(V2/'framework-v2-handoff.zip'),'handoff_zip_files':len(zip_names),
    'original_candidate_manifest_sha256':sha(V2/'reports/CANDIDATE_MANIFEST.json'),
    'integration_targets':manifest['integration_targets'],'baseline_source_drift':drift,
    'source_and_integration_manifest_keys_disjoint':True,'protected_originals':snapshot,
    'active_heavy_processes':processes,'free_GiB':psutil.disk_usage(str(ROOT)).free/2**30,
    'available_RAM_GiB':psutil.virtual_memory().available/2**30,
    'TR12_stopped':True,'original_delivery_changed':False}
(OUT/'local-review.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
gate=state['shared_server_safety']
print(json.dumps({'delivered_files_verified':len(inventory),'integration_targets_verified':len(manifest['integration_targets']),
    'baseline_source_drift':drift,'source_and_integration_manifest_keys_disjoint':True,
    'active_heavy_processes':processes,'free_GiB':proof['free_GiB'],'available_RAM_GiB':proof['available_RAM_GiB'],
    'gate_keys':list(gate),'journal_io_entrypoint_review':gate.get('journal_io_entrypoint_review'),
    'policy_version':read(ROOT/'research/autonomy/policy.json')['policy_version']}))
