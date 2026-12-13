"""Final bounded read-only server/file identity check; no services are changed."""
import json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def main():
    start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);assert not s.get('active_job') and s['status']=='stopped_by_user'
    phase=s['forward_phases']['TR12'];source=ROOT/'runs'/phase['training_run_ids'][-1]
    accept=read_json(ROOT/phase['full_early_stop_recovery_acceptance']['path'])
    gpu=ROOT/accept['GPU_zero_update_acceptance']['path'];gpu=gpu.parent
    original=read_json(source/'remote-job.json');last=read_json(gpu/'remote-job.json')
    report=read_json(ROOT/phase['early_stop_recovery']['path']);point=report['source_point']
    inventory=read_json(ROOT/f'research/autonomy/engineering/terminal-archive-inventory-{source.name}.json')
    rows={r['path']:r for r in inventory['actual']['rows']}
    raw=ROOT/report['recovery_source_root'];index=read_json(raw/'checkpoint-commits/index.json')
    needed={r['path'] for p in index['commits'] for r in [p['checkpoint'],p['prefix'],*p['pending']]}
    params={'run_id':source.name,'source_lease':original,'GPU_lease':last,
        'manifest_sha256':sha256(source/'remote-training-manifest.json'),'index_sha256':sha256(raw/'checkpoint-commits/index.json'),
        'files':{name:rows[name] for name in needed}}
    code='P='+repr(params)+r'''
import pathlib,os,json,subprocess,hashlib,shutil,re
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');uid=os.getuid()
for path in [root,root/'jobs',root/'jobs'/P['run_id']]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=uid:raise ValueError('Private project realpath/owner changed')
job=root/'jobs'/P['run_id']
if json.loads((job/'identity.json').read_text())!=P['source_lease']['identity']:raise ValueError('Source invocation metadata changed')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Frozen source manifest changed')
if hashlib.sha256((job/'checkpoint-commits/index.json').read_bytes()).hexdigest()!=P['index_sha256']:raise ValueError('Retained recovery index changed')
checked=[]
for name,row in P['files'].items():
 path=job/name;st=path.stat()
 if path.is_symlink() or job not in path.resolve().parents or st.st_uid!=uid:raise ValueError('Recovery file ownership/path changed')
 if [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns]!=row['identity']:raise ValueError('Previously fully hashed recovery file identity changed')
 checked.append(name)
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
def props(unit):
 if not re.fullmatch(r'ptcg-hybrid-[a-z0-9-]+\.service',unit):raise ValueError('Unexpected own service')
 result=subprocess.run(['systemctl','--user','show',unit,'--property=Id','--property=LoadState','--property=InvocationID','--property=ExecMainStartTimestampMonotonic','--property=ActiveState','--property=SubState','--property=ControlGroup','--property=Restart'],env=env,text=True,capture_output=True,check=True,timeout=10)
 return dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
services={}
for lease in [P['source_lease'],P['GPU_lease']]:
 v=props(lease['unit']);ident=lease['identity']
 if v.get('LoadState')!='loaded' or v.get('InvocationID')!=ident['invocation_id'] or v.get('ExecMainStartTimestampMonotonic')!=ident['start_monotonic'] or v.get('ControlGroup') or v.get('SubState') not in ('exited','dead','failed'):raise ValueError('Expected invocation is not quiescent')
 services[lease['unit']]=v
timers=subprocess.run(['systemctl','--user','list-timers','ptcg-hybrid-*','--all','--no-legend','--no-pager','--plain'],env=env,text=True,capture_output=True,check=True,timeout=10).stdout
if '.timer' in timers:raise ValueError('An own-project timer needs reconciliation')
print(json.dumps({'source_generation_count':2,'source_recovery_files_unchanged':len(checked),'generations':[19,20],
 'reuse_prior_full_hashes_with_unchanged_file_identities':True,'services':services,'own_project_timers':timers,
 'physical_free_bytes':shutil.disk_usage(root).free,'server_write_or_signal_operations':0}))
'''
    result=subprocess.run(ssh_command(read_json(source/'config.json')),input=code,text=True,encoding='utf-8',capture_output=True,timeout=40)
    if result.returncode:raise RuntimeError(result.stderr[-1000:])
    proof={'at':utcnow(),'read_only':True,'source_run_id':source.name,'full_recovery_acceptance':phase['full_early_stop_recovery_acceptance'],**json.loads(result.stdout)}
    base=ROOT/'releases/github_sync_20261028';proof.update(local_complete_gzip_objects_retained=len(list((base/'objects').glob('*'))),
        local84_release_parts_retained=len(list((base/'release-assets-v2').glob('*.tar'))),full_data_upload_cancelled=(base/'FULL_DATA_UPLOAD_CANCELLED.json').exists())
    assert proof['local_complete_gzip_objects_retained']==19661 and proof['local84_release_parts_retained']==84 and proof['full_data_upload_cancelled']
    out=ROOT/'research/autonomy/TR12-final-preservation-check.json';assert not out.exists();atomic_json(out,proof)
    summary_path=ROOT/'research/autonomy/TR12-final-summary.json';summary=read_json(summary_path);summary['final_preservation_and_quiescence']=ref(out);atomic_json(summary_path,summary)
    elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_FINAL_READONLY_PRESERVATION_AND_TIMERS_CHECK','budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'evidence':ref(out)})
    s['TR12_final_summary']=ref(summary_path);s['updated_at']=utcnow();atomic_json(sp,s)
    cp=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cp);c.update(at=utcnow(),TR12_final_summary=ref(summary_path),budget_snapshot=s['budget_used']);atomic_json(cp,c)
    print({'verified':True,'proof':ref(out),'recovery_files':proof['source_recovery_files_unchanged'],'no_timers':True,'CPU_seconds':elapsed})
if __name__=='__main__':main()
