"""Explicit principal handback and complete offline archive reconciliation."""
from pathlib import Path
import json,os,sys,time
import shutil,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from pb2_remote_transport import bounded_rpc,render,download_archive
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'
FOLDER=BASE/'offline-handoff-20261117'
WINDOW='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/20261117T072631Z_hs2-offline_8bc263'
RETURN=FOLDER/'return-20261117'

def rpc(code,timeout=60,retry_safe=True):
    RETURN.mkdir(exist_ok=True)
    return bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),code,RETURN,time.time()+1200,timeout,retry_safe)

def snapshot():
    result=rpc(render('''import pathlib,json,subprocess,time
w=pathlib.Path(WINDOW)
def read(p):return json.loads(p.read_text()) if p.exists() else None
s=read(w/'control/research/autonomy/state.json');h=s['forward_phases']['HS2']
def props(unit):
 q=subprocess.run(['systemctl','--user','show',unit,'-p','ActiveState','-p','SubState','-p','MainPID','-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ControlGroup','-p','Result','-p','ExecMainStatus'],capture_output=True,text=True,timeout=15)
 d=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
 cg=pathlib.Path('/sys/fs/cgroup')/d.get('ControlGroup','').lstrip('/')
 d['cgroup_empty']=not d.get('ControlGroup') or not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
 return d
a=read(w/'ACTIVATED.json');status=read(w/'STATUS.json')
units={a['lease']['controller_unit']:props(a['lease']['controller_unit'])}
for rid in h.get('training_run_ids',[])+h.get('engineering_run_ids',[])+h.get('evaluation_run_ids',[]):
 p=w/'control/runs'/rid/'remote-job.json'
 if p.exists() and rid.startswith('20261117T'):
  handle=read(p)
  if 'offline' in rid:units[handle['unit']]=dict(expected=handle,actual=props(handle['unit']))
result={'at_unix':time.time(),'status':status,'released':read(w/'RELEASED.json'),'controller_and_workers':units,'active_run_id':s.get('active_run_id'),'active_job':s.get('active_job'),'budget_used':s['budget_used'],'phase':h,'controller_stderr':(w/'controller.stderr.log').read_text()[-5000:],'lease':a['lease']}
print(json.dumps(result))
''',WINDOW=WINDOW),90)
    atomic_json(RETURN/'SERVER_SNAPSHOT.json',result)
    h=result['phase']
    print(json.dumps({k:result[k] for k in ['at_unix','status','released','controller_and_workers','active_run_id','budget_used','controller_stderr']},ensure_ascii=False),flush=True)
    print(json.dumps({'phase_status':h['status'],'models':h.get('models'),'progress':h.get('model_progress'),'offline_runs':h.get('offline_run_manifest'),'active_stage':h.get('active_stage'),'test_result':h.get('test_result'),'search_completed':h.get('search_completed'),'next_action':h.get('next_action')},ensure_ascii=False),flush=True)
    return result

def archive():
    snap=read_json(RETURN/'SERVER_SNAPSHOT.json')
    assert snap['released']['native_active_run_id'] is None
    for unit,value in snap['controller_and_workers'].items():
        actual=value.get('actual',value);expected=value.get('expected',{})
        assert actual['MainPID']=='0' and actual['SubState'] in ('exited','failed','dead') and actual['cgroup_empty']
        if expected:assert actual['InvocationID']==expected['invocation_id'] and actual['ExecMainStartTimestampMonotonic']==expected['start_monotonic']
    assert snap['controller_and_workers'][snap['lease']['controller_unit']]['InvocationID']=='9d6e0e4c313a4a4eba2c33d165f7d6f3'
    remote_manifest=RETURN/'REMOTE_FILE_MANIFEST.json'
    if not remote_manifest.exists():
        v=rpc(render('''import pathlib,json,hashlib
w=pathlib.Path(WINDOW);root=w/'control';s=json.loads((root/'research/autonomy/state.json').read_text());h=s['forward_phases']['HS2'];rows=[];cache={}
def add(p,dest):
 if not p.is_file() or '__pycache__' in p.parts:return
 assert p.resolve()==p and p.stat().st_uid==1005
 st=p.stat();identity=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
 if identity not in cache:
  with p.open('rb') as f:cache[identity]=hashlib.file_digest(f,'sha256').hexdigest()
 rows.append({'remote':str(p),'path':dest,'bytes':st.st_size,'sha256':cache[identity]})
for p in root.rglob('*'):
 if p.is_file():
  rel=p.relative_to(root).as_posix();dest=PREFIX+'/server-control/'+rel if rel in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json'] else rel
  add(p,dest)
for item in h['offline_run_manifest']:
 job=pathlib.Path(item['job']);rid=job.name;cfg=json.loads((root/'runs'/rid/'config.json').read_text());output=cfg['operation_config']['output_folder']
 for p in job.rglob('*'):
  if p.is_file() and 'control' not in p.relative_to(job).parts:add(p,'runs/'+rid+'/offline-server/'+p.relative_to(job).as_posix())
 for p in (job/'control'/output).rglob('*'):
  if p.is_file():
   add(p,'runs/'+rid+'/offline-server/control/'+p.relative_to(job/'control').as_posix())
   if cfg['operation']=='test':add(p,p.relative_to(job/'control').as_posix())
for p in w.iterdir():
 if p.is_file():add(p,PREFIX+'/window/'+p.name)
print(json.dumps({'files':rows,'unique_hashes':len(cache)}))
''',WINDOW=WINDOW,PREFIX=RETURN.relative_to(ROOT).as_posix()),180)
        atomic_json(remote_manifest,v)
    manifest=read_json(remote_manifest);cache={};missing={};reused=[]
    for row in manifest['files']:
        path=ROOT/row['path'];digest=row['sha256']
        if path.is_file() and path.stat().st_size==row['bytes']:
            key=str(path)
            if key not in cache:cache[key]=sha256(path)
            if cache[key]==digest:reused.append(row);continue
        missing.setdefault(digest,row)
    atomic_json(RETURN/'TRANSFER_PLAN.json',{'at':utcnow(),'unique_missing_files':len(missing),'unique_missing_bytes':sum(x['bytes'] for x in missing.values()),'reused_paths':len(reused),'all_mappings':len(manifest['files'])})
    print(json.dumps(read_json(RETURN/'TRANSFER_PLAN.json')),flush=True)
    package_info=RETURN/'PACKAGE.json'
    if not package_info.exists():
        pkg=rpc(render('''import pathlib,json,zipfile,hashlib,os
w=pathlib.Path(WINDOW);target=w/'RETURN-20261117.zip';assert not target.exists()
with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
 for digest,row in FILES.items():
  p=pathlib.Path(row['remote']);assert p.stat().st_size==row['bytes']
  with p.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest
  z.write(p,'blobs/'+digest)
with target.open('rb') as f:os.fsync(f.fileno());digest=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'remote':str(target),'bytes':target.stat().st_size,'sha256':digest}))
''',WINDOW=WINDOW,FILES=missing),180,False)
        atomic_json(package_info,pkg)
    pkg=read_json(package_info);path=RETURN/'server-return.zip'
    if not path.exists() or path.stat().st_size!=pkg['bytes'] or sha256(path)!=pkg['sha256']:
        download_archive(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),ROOT,RETURN,pkg['remote'],path,pkg,time.time()+10800,10000)
    changed=0
    relocated=[]
    with zipfile.ZipFile(path) as z:
        for row in manifest['files']:
            target=ROOT/row['path']
            if target.is_file() and target.stat().st_size==row['bytes'] and sha256(target)==row['sha256']:continue
            if row['path'].startswith(('ptcg_lab/','scripts/')) and target.exists():
                # A forward local repair must not be overwritten by a frozen
                # offline input. Preserve those exact historical bytes apart.
                target=RETURN/'server-control'/row['path'];relocated.append({'remote_mapping':row,'local_historical_copy':target.relative_to(ROOT).as_posix()})
                if 'blobs/'+row['sha256'] not in z.namelist():
                    import base64
                    value=rpc(render("import pathlib,json,base64;print(json.dumps({'bytes':base64.b64encode(pathlib.Path(PATH).read_bytes()).decode()}))",PATH=row['remote']))
                    raw=base64.b64decode(value['bytes']);assert __import__('hashlib').sha256(raw).hexdigest()==row['sha256']
                    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);continue
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                backup=RETURN/'before-archive'/row['path'];backup.parent.mkdir(parents=True,exist_ok=True)
                if not backup.exists():shutil.copyfile(target,backup)
            temp=target.with_name(target.name+'.post-offline-return')
            with z.open('blobs/'+row['sha256']) as source,temp.open('wb') as out:shutil.copyfileobj(source,out);out.flush();os.fsync(out.fileno())
            assert temp.stat().st_size==row['bytes'] and sha256(temp)==row['sha256'];os.replace(temp,target);changed+=1
    atomic_json(RETURN/'LOCAL_ARCHIVE_COMPLETE.json',{'at':utcnow(),'schema':'HS2_POST_OFFLINE_LOCAL_ARCHIVE_v1','all_mapped_files_verified':len(manifest['files']),'new_or_changed_paths':changed,'package':pkg,'historical_input_copies_relocated_for_forward_local_repairs':relocated,'original_SERVER_ONLY_receipts_unchanged':True,'old_LOCAL_FULL_ACK_not_created':True,'server_full_originals_retained':True})
    print(json.dumps(read_json(RETURN/'LOCAL_ARCHIVE_COMPLETE.json')),flush=True)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='archive':archive()
    else:snapshot()
