"""Resume the same native development panel on server CPU, with light local control."""
from pathlib import Path
import argparse,base64,hashlib,io,json,os,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_remote_transport import render,upload_inputs
FOLDER=ROOT/'research/autonomy/activations/PB2-coverage-20261111'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run and run.parent==ROOT/'runs'
    state=read_json(ROOT/'research/autonomy/state.json');ph=state['forward_phases']['PB2'];arm=ph['arms']['OPPONENT_BC']
    assert ph['HDD4_migration']['status']=='complete' and arm['training_finished']
    native=FOLDER/'native-development-v1';deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    parameters={'run_id':a.run,'deadline_unix':deadline,'work_deadline_unix':deadline-120,'project_root':ACTIVE,'project_id':PROJECT,'workers':2,'series_target':360,'original_frozen_schedule_sha256':sha256(native/'FROZEN_BOUND_SCHEDULE.json'),'prior_local_result_ids':sorted(int(p.stem) for p in (native/'results').glob('*.json'))}
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    for name in ['scripts/pb2_native_coverage.py','ptcg_lab/public_cg/metadata.json','research/autonomy/state.json',arm['latest_state_seal']['path'],'research/autonomy/proposals/PB2-coverage-expansion-20261111/COVERAGE_WITH_SUPPLEMENT.json',
                 'research/autonomy/activations/PB2-coverage-20261111/FROZEN_NATIVE_DEVELOPMENT_PLAN.json','research/autonomy/activations/PB2-coverage-20261111/native-development-v1/FROZEN_BOUND_SCHEDULE.json']:
        files[name]=ROOT/name
    for folder in [ROOT/'agents/learned/pb2-shared-support-v1',ROOT/arm['exported_endpoint']['bundle_path'],ROOT/'agents/public/pb1-dhelmise-rule',ROOT/'agents/learned/pb2-opponent-pool-v1']:
        for p in folder.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc':files[p.relative_to(ROOT).as_posix()]=p
    for p in (native/'results').glob('*.json'):files[p.relative_to(ROOT).as_posix()]=p
    if (native/'series.jsonl').exists():files[(native/'series.jsonl').relative_to(ROOT).as_posix()]=native/'series.jsonl'
    # One original blob per hash, not one model copy per deck alias.
    accepted_id=ph['HDD4_migration']['environment_work_run_id']
    prior=read_json(ROOT/'runs'/accepted_id/'FROZEN_WORK_INPUTS.json')
    cache={row['sha256']:ACTIVE+'/jobs/'+accepted_id+'/control/'+row['path'] for row in prior['file_map']}
    parameters['verified_input_cache_root']=ACTIVE+'/jobs/'+accepted_id+'/control'
    package=run/'frozen-inputs.zip';mapping=[];seen=set()
    with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name,path in sorted(files.items()):
            assert not path.is_symlink() and path.resolve().is_relative_to(ROOT);digest=sha256(path)
            row={'path':name,'bytes':path.stat().st_size,'sha256':digest}
            if digest in cache:row['verified_cache_path']=cache[digest]
            mapping.append(row)
            if digest not in seen and digest not in cache:z.write(path,'blobs/'+digest);seen.add(digest)
        z.writestr('INPUTS.json',json.dumps({'file_map':mapping,'parameters':parameters},sort_keys=True))
    atomic_json(run/'SOURCE_INPUTS.json',{'at':utcnow(),'parameters':parameters,'file_map':mapping,'unique_blobs':len(seen),'zip_sha256':sha256(package),'server_CPU_only':True,'local_model_loading_and_four_process_evaluation':False})
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');job=ACTIVE+'/jobs/'+a.run;unit='ptcg-hybrid-native-cpu-'+a.run.rsplit('_',1)[-1]+'.service'
    worker=r'''import pathlib,sys,os,json,zipfile
job=pathlib.Path(JOB);control=job/'control';sys.path.insert(0,str(control));os.chdir(control)
p=json.loads((job/'parameters.json').read_text());os.environ['PTCG_PB2_DEADLINE']=str(p['work_deadline_unix'])
from ptcg_lab.io import read_json,atomic_json,sha256
folder=control/'research/autonomy/activations/PB2-coverage-20261111/native-development-v1'
assert sha256(folder/'FROZEN_BOUND_SCHEDULE.json')==p['original_frozen_schedule_sha256']
assert sys.prefix==p['project_root']+'/.venv' and os.environ['CUDA_VISIBLE_DEVICES']==''
from scripts.pb2_native_coverage import main
if __name__=='__main__':
 sys.argv=['pb2_native_coverage.py','--run',p['run_id'],'--workers',str(p['workers'])];main()
 result=read_json(control/'runs'/p['run_id']/'metrics.json')
 result.update(actual_host_scope='Linux HDD4 server CPU; prior completed original rows retained',server_CPU_workers=p['workers'],no_local_memory_heavy_evaluation=True)
 atomic_json(job/'metrics.json',result);atomic_json(folder/'metrics.json',result)
 with zipfile.ZipFile(job/'native-results.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
  for f in folder.rglob('*'):
   if f.is_file() and (not f.name.startswith('optional-environment-imports') or f.stat().st_size<2*2**20):z.write(f,f.relative_to(folder).as_posix())
'''.replace('JOB',repr(job)).encode()
    def rpc(code,timeout=60,*,retry_safe=False):
        for attempt in range(3 if retry_safe else 1):
            try:
                x=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=timeout)
                if x.returncode==0:return json.loads(x.stdout)
                detail=x.stderr[-5000:];status=x.returncode
            except subprocess.TimeoutExpired as exc:detail=str(exc);status=None
            with (run/'ssh-errors.log').open('a',encoding='utf-8') as f:f.write(utcnow()+' attempt='+str(attempt+1)+' '+detail+'\n')
            if not retry_safe or status not in (None,255) or attempt==2 or time.time()+timeout+10>float(os.environ['PTCG_PB2_DEADLINE']):
                raise RuntimeError('Original bounded RPC failed; preserve existing service, rows and fees; never reinitialize the case')
            time.sleep(3)
    upload_inputs(config,run,package,ACTIVE,PROJECT,rpc)
    setup=render(r'''import pathlib,json,os,base64,zipfile,io,hashlib,subprocess,signal,time
signal.alarm(150)
p=PARAMETERS;root=pathlib.Path(p['project_root']);assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':p['project_id'],'uid':1005,'root':str(root)}
job=root/'jobs'/p['run_id'];assert job.is_dir() and job.resolve()==job;control=job/'control';control.mkdir(mode=0o700);blobs=job/'input-blobs';blobs.mkdir(mode=0o700)
package=job/'inputs.zip'
with package.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==ZIP_SHA
with zipfile.ZipFile(package) as z:
 inputs=json.loads(z.read('INPUTS.json'));assert inputs['parameters']==p
 for name in z.namelist():
  if not name.startswith('blobs/'):continue
  digest=name.split('/')[1];assert len(digest)==64;raw=z.read(name);assert hashlib.sha256(raw).hexdigest()==digest
  with (blobs/digest).open('xb') as f:f.write(raw)
 checked={}
 for row in inputs['file_map']:
  rel=pathlib.Path(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
  source=blobs/row['sha256']
  if row.get('verified_cache_path'):
   source=pathlib.Path(row['verified_cache_path']);cache_root=pathlib.Path(p['verified_input_cache_root'])
   assert source.resolve().is_relative_to(cache_root) and not source.is_symlink() and source.stat().st_uid==1005
   if row['sha256'] not in checked:
    with source.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']
    checked[row['sha256']]=True
  target=control/rel;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);assert source.stat().st_size==row['bytes'];os.link(source,target)
with (job/'parameters.json').open('x') as f:json.dump(p,f)
with (control/'server-native.py').open('wb') as f:f.write(base64.b64decode(WORKER))
(control/'runs'/p['run_id']).mkdir(mode=0o700,parents=True);(job/'tmp/home').mkdir(mode=0o700,parents=True)
remaining=int(p['deadline_unix']-time.time())-30;assert 60<remaining<=1800
command=['systemd-run','--user','--quiet','--unit='+UNIT,'--service-type=exec','--expand-environment=no','--remain-after-exit','--working-directory='+str(control),'--property=RuntimeMaxSec='+str(remaining),'--property=TimeoutStopSec=45s','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=MemoryMax='+str(8*2**30),'--property=MemorySwapMax=0','--property=TasksMax=128','--property=CPUQuota=200%','--property=CPUWeight=20','--property=Nice=10','--property=UMask=0077','--property=StandardOutput=append:'+str(job/'stdout.log'),'--property=StandardError=append:'+str(job/'stderr.log'),'--setenv=CUDA_VISIBLE_DEVICES=','--setenv=PYTHONDONTWRITEBYTECODE=1','--setenv=PYTHONNOUSERSITE=1','--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1','--setenv=HOME='+str(job/'tmp/home'),'--setenv=TMPDIR='+str(job/'tmp'),'--setenv=XDG_CACHE_HOME='+str(job/'tmp/cache'),str(root/'.venv/bin/python'),'-B',str(control/'server-native.py')]
subprocess.run(command,capture_output=True,text=True,check=True,timeout=15)
s=subprocess.run(['systemctl','--user','show',UNIT,'-p','InvocationID','-p','ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10);d=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
print(json.dumps({'unit':UNIT,'invocation_id':d['InvocationID'],'start_monotonic':d['ExecMainStartTimestampMonotonic']}))
''',PARAMETERS=parameters,ZIP_SHA=sha256(package),WORKER=base64.b64encode(worker).decode(),UNIT=unit)
    handle=rpc(setup,180);atomic_json(run/'remote-job.json',handle)
    status=r'''import pathlib,json,subprocess,signal
signal.alarm(20)
h=HANDLE;job=pathlib.Path(JOB)
x=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);d=dict(r.split('=',1) for r in x.stdout.splitlines() if '=' in r);assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic']
terminal=d['ActiveState'] in ('inactive','failed') or d['ActiveState']=='active' and d['SubState']=='exited'
if terminal and d['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
o={'terminal':terminal,'properties':d}
f=job/'control/research/autonomy/activations/PB2-coverage-20261111/native-development-v1/metrics.json'
if f.exists():
 v=json.loads(f.read_text());o['series_returned']=v['series_returned'];o['series_target']=v['series_target']
if terminal:
 o['stderr_tail']=(job/'stderr.log').read_text()[-5000:]
 f=job/'metrics.json'
 if f.exists():o['metrics']=json.loads(f.read_text())
print(json.dumps(o))
'''.replace('HANDLE',repr(handle)).replace('JOB',repr(job))
    while True:
        row=rpc(status,30,retry_safe=True);atomic_json(run/'progress.json',dict(row,at=utcnow()))
        if row['terminal']:break
        time.sleep(10)
    atomic_json(run/'remote-terminal.json',row)
    if row['properties']['Result']!='success' or row['properties']['ExecMainStatus']!='0' or 'metrics' not in row:raise RuntimeError('Server development segment failed; preserve original remote completed rows and exact invocation')
    package=run/'native-results.zip';offset=0
    while True:
        script="import pathlib,json,base64,hashlib\np=pathlib.Path("+repr(job+'/native-results.zip')+")\nwith p.open('rb') as f:f.seek("+str(offset)+");b=f.read(512*1024)\nprint(json.dumps({'bytes':p.stat().st_size,'offset':"+str(offset)+",'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()}))"
        frame=rpc(script,30,retry_safe=True);data=base64.b64decode(frame['base64'],validate=True);assert frame['offset']==offset and hashlib.sha256(data).hexdigest()==frame['sha256']
        with package.open('xb' if offset==0 else 'ab') as f:f.write(data)
        offset+=len(data)
        if offset==frame['bytes']:break
        assert data
    with zipfile.ZipFile(package) as z:
        for info in z.infolist():
            rel=Path(info.filename);assert not rel.is_absolute() and '..' not in rel.parts;target=native/rel;target.parent.mkdir(parents=True,exist_ok=True)
            temp=target.with_name(target.name+'.server-incoming')
            with z.open(info) as source,temp.open('xb') as dest:
                while chunk:=source.read(256*1024):dest.write(chunk)
            if target.exists() and sha256(target)!=sha256(temp):
                if rel.as_posix()=='series.jsonl':
                    with target.open('rb') as old,temp.open('rb') as new:
                        while chunk:=old.read(256*1024):assert new.read(len(chunk))==chunk,'Previously committed BO3 prefix changed'
                elif rel.as_posix()!='metrics.json':raise ValueError('An original completed immutable BO3/evidence file differs: '+str(rel))
            os.replace(temp,target)
    atomic_json(run/'metrics.json',row['metrics']);print({'complete':row['metrics']['complete'],'series_returned':row['metrics']['series_returned'],'series_target':360,'server_CPU_workers':2,'local_model_workers':0},flush=True)

if __name__=='__main__':main()
