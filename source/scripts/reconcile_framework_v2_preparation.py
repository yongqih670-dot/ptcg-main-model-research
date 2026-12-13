"""Retain failed execution, prove complete inputs/no PPO, fetch CPU archive proof."""
from pathlib import Path
import base64,hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.archive_ack import archive_root,validate_ack
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
run=ROOT/'runs/20261029T151718Z_framework-v2-network-baseline4-0-repair1_e7d29e'
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_job'] is None
terminal=read_json(run/'remote-terminal.json');attempt=read_json(run/'attempts.json')[-1]
assert attempt['exit_code']==1 and attempt['status']=='failed' and terminal['service_properties']['ControlGroup']==''
config=read_json(run/'config.json');sources=read_json(run/'remote-source.json')
params={'lease':terminal,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
    'systemd_sha256':sources['ptcg_lab/systemd_job.py'],
    'worker_sha256':sources['ptcg_lab/framework_v2_performance.py']}
code='P='+repr(params)+r'''
import pathlib,os,json,sys,hashlib,base64,time
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');l=P['lease'];job=root/'jobs'/l['run_id'];uid=os.getuid()
for p in [root,job,job/'control/ptcg_lab/systemd_job.py',job/'control/ptcg_lab/framework_v2_performance.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=uid:raise ValueError('Owned preparation source differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['systemd_sha256']:raise ValueError('Control source differs')
if hashlib.sha256((job/'control/ptcg_lab/framework_v2_performance.py').read_bytes()).hexdigest()!=P['worker_sha256']:raise ValueError('Frozen worker differs')
raw=(job/'training-manifest.raw.json').read_bytes()
if hashlib.sha256(raw).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
m=json.loads(raw)
sys.path.insert(0,str(job/'control'));from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(l['unit'])
if not systemd_job.terminal(props) or props.get('ControlGroup') or systemd_job.identity(props,boot)!=l['identity']:raise ValueError('Same failed invocation not empty/terminal')
for index,item in enumerate(m['files']):
 request=json.loads((job/'requests'/f'{index:03d}.json').read_text())
 if request!={'index':index,'manifest_sha256':P['manifest_sha256'],'sha256':item['sha256']}:raise ValueError('Committed blob receipt differs')
 p=job/'stage'/item['file'];s=p.stat()
 if p.is_symlink() or s.st_uid!=uid or s.st_size!=item['bytes']:raise ValueError('Committed raw input differs')
for row in m['file_map']:
 source=job/'stage'/(row['sha256']+'.blob');target=job/'control'/row['path'];s=source.stat();t=target.stat()
 if target.is_symlink() or t.st_uid!=uid or (s.st_dev,s.st_ino,s.st_size)!=(t.st_dev,t.st_ino,row['bytes']):raise ValueError('Verified materialized input differs')
paths=list((job/'framework-v2-performance/work').glob('*/job/checkpoint.pt'))
if paths:raise ValueError('Model initialization/checkpoint occurred; do not claim zero optimizer work')
log=(job/'logs/payload.log').read_text()
if "KeyError: 'series_id'" not in log or "compact_record(row['summary']" not in log:raise ValueError('Different preparation fault')
report=job/'framework-v2-prior-CPU-archive.json';raw=report.read_bytes()
if report.is_symlink() or report.stat().st_uid!=uid or len(raw)>256*1024:raise ValueError('Bounded prior CPU metadata differs')
print(json.dumps({'at_unix':time.time(),'read_only':True,'failed_run_id':l['run_id'],
 'terminal_same_invocation':True,'service_exit_code':int(props['ExecMainStatus']),'cgroup_empty':True,
 'all_input_blobs_committed_and_materialized':True,'complete_input_count':len(m['files']),
 'no_PPO_or_model_initialization':True,'new_scientific_decisions':0,
 'content_hash_reused_from_original_commit_and_materialization_checks':True,
 'prior_CPU_archive_report':{'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'base64':base64.b64encode(raw).decode()}}))
'''
started=time.monotonic();r=subprocess.run(ssh_command(config),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1800:])
actual=json.loads(r.stdout);raw=base64.b64decode(actual['prior_CPU_archive_report'].pop('base64'))
assert hashlib.sha256(raw).hexdigest()==actual['prior_CPU_archive_report']['sha256']
dest=run/'remote-results/framework-v2-prior-CPU-archive.json';dest.write_bytes(raw);prior=read_json(dest);assert prior['complete']
folder=archive_root(run/'online-archive');acks=[]
for p in (folder/run.name/'acks').glob('*.json'):
    ack=read_json(p);validate_ack(ack,run.name,terminal['lease_epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
    assert (folder/ack['archive_relative']).stat().st_size==ack['storage']['bytes'];acks.append(ack)
expected={(x['sha256'],x['bytes']) for x in prior['source_files']};received={(x['sha256'],x['bytes']) for x in acks if x['object'].startswith('framework-v2-objects/cpu-recovery/')}
assert expected<=received
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
atomic_json(OUT/'CPU-full-archive-accepted.json',dict(at=utcnow(),complete=True,CPU_difference=ref(OUT/'CPU-acceptance.json'),
    transfer_run_id=run.name,complete_raw_source_objects=len(prior['source_files']),
    complete_raw_bytes=sum(x['bytes'] for x in prior['source_files']),
    all_original_raw_SHA256_verified_by_durable_receiver=True,compressed_SHA256_evidence_retained=True,
    two_recovery_points_and_original_references_covered=True,
    server_cold_restore_reused=ref(ROOT/'runs/20261029T142555Z_framework-v2-checkpoint-difference_fdf744/remote-results/framework-v2-fresh-result.json'),
    local_new_archive_cold_restore_reexecuted=False,originals_deleted=0,
    containing_performance_attempt_remains_failed=True,transfer_evidence=ref(dest)))
directory=OUT/'repairs/FIXTURE_SUMMARY_02';directory.mkdir(parents=True,exist_ok=True)
proof=dict(at=utcnow(),failed_run_id=run.name,failed_attempt=attempt,actual_readonly_reconciliation=actual,
    observation_wall_seconds=time.monotonic()-started,complete_staged_inputs_reusable=True,
    source_manifest_sha256=sha256(run/'remote-training-manifest.json'),source_identity=terminal['identity'],
    original_failure_deadline_and_costs_unchanged=True)
atomic_json(directory/'terminal-preparation-proof.json',proof)
print({'failed_run_id':run.name,'actual_exit_code':1,'failure_seconds':attempt['seconds'],
    'complete_staged_inputs':actual['complete_input_count'],'PPO_steps':0,
    'CPU_recovery_archive_complete':True,'CPU_recovery_archive_objects':len(prior['source_files'])})
