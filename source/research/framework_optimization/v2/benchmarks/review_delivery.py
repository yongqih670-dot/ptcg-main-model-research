"""Read-only local package/patch review. Does not import a server dispatcher."""
import ast,base64,hashlib,json,os,subprocess,sys,tempfile,types,zipfile
from pathlib import Path
from unittest.mock import patch
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2];sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import atomic_json,full_hash,read

def package(config):
    path=V2/'patches/route/ptcg_lab/server_trial.py';tree=ast.parse(path.read_text(encoding='utf-8'))
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('remote_source_files','trial_source_files')]
    scope=types.ModuleType('ptcg_lab.framework_v2_scope');scope.admit=lambda *a:True
    names={'__name__':'ptcg_lab.delivery_package_review','__package__':'ptcg_lab','Path':Path,'read_json':read,'sha256':lambda p:full_hash(p)[0]}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),names)
    # Scope admission is intentionally stubbed ONLY to measure a local frame.
    # This is not execution/admission evidence and cannot create a server job.
    with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':scope}):files=names['trial_source_files'](ROOT,ROOT,config)
    for p in (V2/'patches/route/ptcg_lab').glob('*.py'):
        name='ptcg_lab/'+p.name
        if name in files:files[name]=p.read_bytes()
    wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n'
    files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
    return files

def dependency_closure(files,entrypoints):
    visited=set();missing=set()
    def visit(name):
        if name in visited:return
        visited.add(name)
        if name not in files:missing.add(name);return
        tree=ast.parse(files[name]);module=name[:-3].replace('/','.');parent=module.rsplit('.',1)[0]
        # Check all imports conservatively, including alternate-role branches.
        for n in ast.walk(tree):
            targets=[]
            if isinstance(n,ast.ImportFrom) and n.level:
                parts=parent.split('.')
                base='.'.join(parts[:len(parts)-n.level+1]);target='.'.join(x for x in (base,n.module) if x)
                targets=[target] if n.module else [target+'.'+a.name for a in n.names]
            elif isinstance(n,ast.ImportFrom) and n.module and n.module.startswith('ptcg_lab.'):targets=[n.module]
            elif isinstance(n,ast.Import):targets=[a.name for a in n.names if a.name.startswith('ptcg_lab.')]
            for target in targets:
                if not target.startswith('ptcg_lab'):continue
                candidate=target.replace('.','/')+'.py'
                if candidate not in files and target.replace('.','/')+'/__init__.py' in files:candidate=target.replace('.','/')+'/__init__.py'
                visit(candidate)
    for entry in entrypoints:visit(entry)
    return sorted(visited),sorted(missing)

def main():
    config=read(V2/'reports/server-job-config.draft.json');files=package(config)
    for name,data in files.items():compile(data,name,'exec')
    # Construct exactly the journal manifest fields and a conservative identity
    # envelope. Source payload is exact, runtime lease/deadline are placeholders.
    manifest={'schema_version':1,'mode':'journal_io_check','files':[],'file_map':[],
        'existing_restore_source':config['existing_restore_source'],'engineering_only':True,'model_selection_forbidden':True,
        'no_training_updates':True,'reserved_future_bytes':256*2**20,'server_resource_profile':config['server_resource_profile'],
        'framework_v2_acceptance':config['framework_v2_acceptance'],'framework_v2_approved':True}
    raw=json.dumps(manifest,indent=2).encode();payload={name:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for name,data in files.items()}
    frame={'sequence':999999999,'operation':'initialize','mode':'journal_io_check','project_id':config['project_id'],
        'run_id':'20261029T235959Z_framework-v2-checkpoint-difference_ffffff','unit':'ptcg-hybrid-trial-ffffff-999999999.service',
        'lease_epoch':999999999,'deadline_unix':9999999999.999999,'files':payload,'agent_sha256':'f'*64,
        'manifest_sha256':hashlib.sha256(raw).hexdigest(),'manifest_base64':base64.b64encode(raw).decode(),'gpu_index':None,'gpu_uuid':None}
    count=len(json.dumps(frame,separators=(',',':')).encode()+b'\n')
    reached,missing=dependency_closure(files,['ptcg_lab/framework_v2_checkpoint.py','ptcg_lab/server_trial_worker.py','ptcg_lab/server_trial_agent.py'])
    # Removed modules are permitted only in known unexecuted alternate-role
    # function bodies; report them rather than claiming a full import closure.
    result=dict(source_files=len(files),raw_source_bytes=sum(map(len,files.values())),initialize_frame_bytes=count,maximum_frame_bytes=2**20,
        margin_bytes=2**20-count,compiled_all=True,conservative_all_branch_missing_imports=missing,
        scope_admission_stubbed_for_packaging_only=True,server_job_started=False,
        source_sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()},reachable_modules=reached)
    if count>2**20:raise ValueError('Actual initialize frame exceeds original SSH frame bound')
    # A fresh local interpreter imports the exact packet's CPU dependency
    # paths. It never calls payload.main, creates a ticket, or opens SSH.
    with tempfile.TemporaryDirectory(dir=V2/'work',prefix='package-review-') as directory:
        archive=Path(directory)/'source.zip'
        with zipfile.ZipFile(archive,'w') as z:
            for name,data in files.items():z.writestr(name,data)
        code='''import sys,psutil
psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-3:])
sys.path.insert(0,sys.argv[1])
import ptcg_lab.framework_v2_checkpoint,ptcg_lab.server_trial_worker,ptcg_lab.bounded_checkpoint_audit,ptcg_lab
assert sys.argv[1] in ptcg_lab.__file__
print("exact local CPU source packet imports passed")
'''
        smoke=subprocess.run([sys.executable,'-B','-c',code,str(archive)],capture_output=True,text=True,timeout=45,env={**os.environ,'CUDA_VISIBLE_DEVICES':''})
        result['local_exact_packet_import_returncode']=smoke.returncode;result['local_exact_packet_import_stdout']=smoke.stdout;result['local_exact_packet_import_stderr']=smoke.stderr
    atomic_json(V2/'reports/PACKAGE_REVIEW.json',result)
    if smoke.returncode:raise ValueError('Exact local packet import failed: '+smoke.stderr)
    print(json.dumps({k:result[k] for k in ('source_files','initialize_frame_bytes','margin_bytes','conservative_all_branch_missing_imports')}))
if __name__=='__main__':main()
