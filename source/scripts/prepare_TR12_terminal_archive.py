"""Register the exact terminal inventory and reuse hash-bound durable originals."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.volume_scope import AUTH,PARENT

root=Path(__file__).resolve().parents[1];start=time.perf_counter()
sp=root/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_job') and not (root/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(root,state)
rid='20261028T060043Z_tr12-volume-segment-001_a709d8';source=root/'runs'/rid
base=read_json(source/'config.json');obs=read_json(sorted((source/'controller-failure-observations').glob('*.json'))[-1])
inv=root/f'research/autonomy/engineering/terminal-archive-inventory-{rid}.json';measured=read_json(inv)['actual']
known=dict(measured['required_hashes'])
for name,row in obs['files'].items():known[name]=row['sha256']
for point in obs['files']['checkpoint-commits/index.json']['data']['commits']:
    for row in [point['checkpoint'],point['prefix'],*point['pending']]:known[row['path']]=row['sha256']
for row in obs['files']['league.json']['data']['snapshots']:known[row['path']]=row['sha256']
catalogue={}
for parent in [rid,PARENT,*state['forward_phases']['TR12']['engineering_run_ids']]:
    archive=root/'runs'/parent/'online-archive'
    for ap in sorted((archive/parent/'acks').glob('*.json')):
        ack=read_json(ap);assert ack['run_id']==parent
        catalogue.setdefault(ack['sha256'],(archive,ap,ack))
reuse=[]
for row in measured['rows']:
    digest=known.get(row['path'])
    if digest not in catalogue:continue
    archive,ap,ack=catalogue[digest];assert ack['bytes']==row['bytes']
    reuse.append({'path':row['path'],'sha256':digest,'bytes':row['bytes'],
        'archive_root':archive.relative_to(root).as_posix(),
        'ACK':{'path':ap.relative_to(root).as_posix(),'sha256':sha256(ap)}})
name='TR12_TERMINAL_ARCHIVE_001';assert name not in state['research_stage']['engineering_tasks']
cfg={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
cfg.update(job_kind='server_artifact_archive',hypothesis_id=name,budget_hypothesis_id='TR12',forward_phase='TR12',TR12_authorization=AUTH,
    source_run_id=rid,source_root=base['server_project_root'],workers=1,maximum_attempts=1,engineering_only=True,no_training_updates=True,
    server_read_only=True,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
    source_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
    maximum_source_files=1024,source_inventory_evidence={'path':inv.relative_to(root).as_posix(),'sha256':sha256(inv)},
    lossless_wire_compression=True,required_hashes=known,reuse_compressed_local_sources=reuse,
    primary_change='Complete the measured terminal TR12 archive, reusing existing full-hash gzip originals and transferring only missing content.',
    success_criteria='All951 files and380708061 original bytes accounted for with exact SHA and fsync; no server changes, training, source deletion or scientific count reset.')
cp=root/'configs/TR12/terminal-archive-001.json';pp=root/f'research/autonomy/preregistrations/{name}.json'
assert not cp.exists() and not pp.exists();atomic_json(cp,cfg)
atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'requested_wall_seconds_max':1800,'allowed_job_kinds':['server_artifact_archive'],'config_hashes':[canonical_hash(cfg)]})
state['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
validate_stage_job(root,cfg,read_json(root/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(root,cfg,state)
elapsed=time.perf_counter()-start;state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
state.setdefault('engineering_events',[]).append({'at':utcnow(),'event':name+'_REGISTRATION','budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
state['updated_at']=utcnow();atomic_json(sp,state)
print({'config':cp.relative_to(root).as_posix(),'reused_files':len(reuse),'raw_network_bytes_avoided':sum(r['bytes'] for r in reuse)})
