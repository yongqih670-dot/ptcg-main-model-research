"""Prepare the private Linux paired-search library without a scientific run."""
from pathlib import Path
import json
import os
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'scripts')]
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from pb2_remote_transport import bounded_rpc,render,upload_inputs,download_archive
from hs3_launch_branch_training import BASE,AUTH,LOCK,AUTONOMY,ref


def main():
    start=time.monotonic()
    deadline=time.time()+360
    os.environ['PTCG_PB2_DEADLINE']=str(deadline)
    state=read_json(AUTONOMY/'state.json')
    assert not state['active_run_id'] and not LOCK.exists()
    assert read_json(AUTH)['latest_main_chat_user_storage_authorization']
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs3-build_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/rid
    run.mkdir()
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    profile=read_json(ROOT/state['forward_phases']['HS3']['evaluation_storage_profile']['path'])
    prior=state['forward_phases']['PF1']['last_evaluation_run_id']
    paths=Path('data/competition/ptcg_engine_playground/ptcgProgram 22')
    sdk={p.name:ROOT/p for p in paths.iterdir() if p.is_file() and (p.suffix=='.h' or p.name=='Export.cpp')}
    inputs={**sdk,'hs3_paired_search.cpp':ROOT/'ptcg_lab/hs3_paired_search.cpp'}
    manifest={k:{'sha256':sha256(v),'bytes':v.stat().st_size} for k,v in inputs.items()}
    package=run/'native-build-inputs.zip'
    with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,p in inputs.items():
            z.write(p,name)
    def rpc(code,timeout=45,retry_safe=False):
        return bounded_rpc(config,code,run,deadline,timeout,retry_safe)
    pre=render('''import json,pathlib,shutil,os,subprocess,sys
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(ROOT_PATH,PROJECT_ID);used,_,_=observed_bytes(root,PROFILE,completion_cache=True)
assert used+64*2**20<=PROFILE['hard_max_bytes'] and shutil.disk_usage(root).free>=20*2**30+64*2**20
r=subprocess.run(['systemctl','--user','list-units','--state=running,activating,deactivating','--no-legend','--plain'],capture_output=True,text=True,check=True,timeout=10)
assert not any('ptcg-' in line for line in r.stdout.splitlines())
print(json.dumps({'bytes_before_build':used,'physical_free_bytes':shutil.disk_usage(root).free,'new_research_raw':0}))
''', CONTROL=ACTIVE+'/jobs/'+prior+'/control',ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,PROFILE=profile)
    with exclusive(AUTONOMY/'hs3-eval-native-preparation.lock'):
        with LOCK.open('x') as f:
            json.dump({'run_id':rid,'pid':os.getpid(),'job_kind':'HS3_cpu_build_preparation'},f)
        try:
            atomic_json(run/'CPU_PREPARATION_ADMISSION.json',rpc(pre,65,True))
            upload_inputs(config,run,package,ACTIVE,PROJECT,rpc)
            build=render('''import hashlib,json,os,pathlib,resource,shutil,subprocess,zipfile,time
job=pathlib.Path(JOB);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
staged=job/'src';staged.mkdir()
with (job/'inputs.zip').open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==ZIP_SHA
with zipfile.ZipFile(job/'inputs.zip') as z:
 assert set(z.namelist())==set(MANIFEST)
 for name,row in MANIFEST.items():
  p=staged/name;assert p.parent==staged
  data=z.read(name);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
  with p.open('xb') as f:f.write(data)
compiler=shutil.which('c++');assert compiler
def limits():
 os.nice(10);resource.setrlimit(resource.RLIMIT_CPU,(95,100));resource.setrlimit(resource.RLIMIT_AS,(3*2**30,3*2**30))
start=time.monotonic();out=job/'hs3_pair.so'
with (job/'build.log').open('x') as log:
 r=subprocess.run([compiler,'-std=c++20','-O2','-shared','-fPIC','-I',str(staged),str(staged/'hs3_paired_search.cpp'),'-o',str(out)],text=True,stdout=log,stderr=log,timeout=110,preexec_fn=limits)
if r.returncode:
 print(json.dumps({'compiler_exit':r.returncode,'build_wall_seconds':time.monotonic()-start,'log_tail':(job/'build.log').read_text(errors='replace')[-4500:]}))
else:
 with out.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
 print(json.dumps({'bytes':out.stat().st_size,'sha256':digest,'compiler_exit':0,'build_wall_seconds':time.monotonic()-start,'name':out.name}))
''',JOB=ACTIVE+'/jobs/'+rid,ZIP_SHA=sha256(package),MANIFEST=manifest)
            result=rpc(build,135)
            atomic_json(run/'ACTUAL_LINUX_NATIVE_BUILD.json',{'at':utcnow(),'input_hashes':manifest,**result})
            print(json.dumps(result),flush=True)
            if result['compiler_exit']:
                return
            out=BASE/'hs3_pair_linux.so'
            download_archive(config,ROOT,run,ACTIVE+'/jobs/'+rid+'/'+result['name'],out,result,deadline,int(deadline-time.time()-70))
            atomic_json(BASE/'LINUX_PAIRED_NATIVE_PREPARED.json',{'at':utcnow(),'build':ref(run/'ACTUAL_LINUX_NATIVE_BUILD.json'),
                        'binary':ref(out),'private_owned_root_build':True,'CPU_elapsed_seconds':time.monotonic()-start,'new_raw':0,
                        'Linux_runtime_game_acceptance_still_required':True})
        finally:
            assert read_json(LOCK)['run_id']==rid
            LOCK.unlink()


if __name__=='__main__':
    main()
