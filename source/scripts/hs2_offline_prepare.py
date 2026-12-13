"""Stage the finite server delegate while the existing local run stays active."""
from pathlib import Path
import json,os,sys,time,uuid,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_remote_transport import render,bounded_rpc,upload_inputs


def main():
    base=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116';folder=base/'offline-handoff-20261117'
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['HS2'];old=s['forward_phases']['HS1']
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-offline_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();deadline=time.time()+1800;os.environ['PTCG_PB2_DEADLINE']=str(deadline)
    files={}
    for top in ['ptcg_lab','scripts']:
        for f in (ROOT/top).rglob('*.py'):
            if '__pycache__' not in f.parts:files[f.relative_to(ROOT).as_posix()]=f
    files['ptcg_lab/public_cg/metadata.json']=ROOT/'ptcg_lab/public_cg/metadata.json'
    refs=[h[k] for k in ['authority','protocol','complete_data_index','training_deck_prior','model_protocol','data_roster','packages','prediction_storage_profile']]
    refs+=[h['real_GPU_difference_acceptance']['metrics'],h['recovery_control']['CPU_acceptance']['metrics'],old['search_template'],old['search_protocol'],old['search_schedule'],
        old['search_completed']['S0']['metrics'],old['search_completed']['S0']['series'],read_json(ROOT/h['model_protocol']['path'])['historical_reference_model']]
    refs+=list(h['models']['large'][k] for k in ['model','complete_selected_state','metrics'])
    refs+=[{'path':(base/'POST_PREDICTION_PROGRAM_READY.json').relative_to(ROOT).as_posix(),'sha256':sha256(base/'POST_PREDICTION_PROGRAM_READY.json')},
        {'path':(base/'post-prediction-001/SEARCH_FORWARD_DESIGN.json').relative_to(ROOT).as_posix(),'sha256':sha256(base/'post-prediction-001/SEARCH_FORWARD_DESIGN.json')},
        {'path':'research/autonomy/authorizations/HS2-sixhour-offline-handoff-20261117.json','sha256':sha256(ROOT/'research/autonomy/authorizations/HS2-sixhour-offline-handoff-20261117.json')}]
    for binding in refs:assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    template=read_json(ROOT/old['search_template']['path']);schedule=read_json(ROOT/old['search_schedule']['path'])
    for spec in [template['D'],template['profile_opponent']['policy'],*[v['policy'] for v in schedule['opponents'].values()]]:
        for f in (ROOT/spec['path']).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':files[f.relative_to(ROOT).as_posix()]=f
    ids=[*old['data_job_ids'],*old['engineering_run_ids'],*old['training_run_ids'],*old['evaluation_run_ids'],*h['data_run_ids'],*h['engineering_run_ids'],*h['training_run_ids'],*h['evaluation_run_ids']]
    cache={}
    for source_id in ids:
        source=ROOT/'runs'/source_id/'SOURCE_INPUTS.json'
        if source.exists() and (source.parent/'remote-job.json').exists():
            for row in read_json(source)['files']:cache[row['sha256']]=ACTIVE+'/jobs/'+source_id+'/control/'+row['path']
    large=h['models']['large']
    for key in ['model','complete_selected_state','metrics']:
        binding=large[key];cache[binding['sha256']]=ACTIVE+'/jobs/'+large['run_id']+'/control/'+binding['path']
    mapping=[];archive=run/'frozen-inputs.zip';seen=set()
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name,path in sorted(files.items()):
            digest=sha256(path);row={'path':name,'bytes':path.stat().st_size,'sha256':digest}
            if digest in cache:row['cached_path']=cache[digest]
            elif digest not in seen:z.write(path,'blobs/'+digest);seen.add(digest)
            mapping.append(row)
        z.writestr('INPUTS.json',json.dumps({'files':mapping}))
    atomic_json(run/'SOURCE_INPUTS.json',{'at':utcnow(),'files':mapping,'zip_sha256':sha256(archive),'new_training_jobs_started':0})
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    def rpc(code,timeout=60,retry_safe=False):return bounded_rpc(config,code,run,deadline,timeout,retry_safe)
    upload_inputs(config,run,archive,ACTIVE,PROJECT,rpc);job=ACTIVE+'/jobs/'+rid
    result=rpc(render(r'''import pathlib,json,os,hashlib,zipfile,subprocess,shutil,signal
signal.alarm(180)
job=pathlib.Path(JOB);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
control=job/'control';control.mkdir(mode=0o700);blobs=job/'input-blobs';blobs.mkdir(mode=0o700)
assert hashlib.file_digest((job/'inputs.zip').open('rb'),'sha256').hexdigest()==ZIP_SHA
with zipfile.ZipFile(job/'inputs.zip') as z:
 manifest=json.loads(z.read('INPUTS.json'))
 for name in z.namelist():
  if name.startswith('blobs/'):
   digest=name.split('/')[1];value=z.read(name);assert hashlib.sha256(value).hexdigest()==digest;(blobs/digest).write_bytes(value)
 checked=set()
 for row in manifest['files']:
  rel=pathlib.Path(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
  source=pathlib.Path(row['cached_path']) if row.get('cached_path') else blobs/row['sha256']
  assert source.resolve()==source and source.is_relative_to(pathlib.Path(ROOT_PATH)/'jobs') and source.stat().st_uid==1005 and source.stat().st_size==row['bytes']
  if row['sha256'] not in checked:assert hashlib.file_digest(source.open('rb'),'sha256').hexdigest()==row['sha256'];checked.add(row['sha256'])
  target=control/rel;target.parent.mkdir(parents=True,exist_ok=True);os.link(source,target)
(job/'INPUT_MANIFEST.json').write_text(json.dumps(manifest))
linger=subprocess.run(['loginctl','show-user','project_user','-p','Linger'],capture_output=True,text=True,check=True,timeout=10).stdout.strip()
assert linger=='Linger=yes','User manager persistence is not proven; no offline activation'
print(json.dumps({'job':str(job),'control':str(control),'staged_files':len(manifest['files']),'input_zip_sha256':ZIP_SHA,'linger':linger,'free_bytes':shutil.disk_usage(job).free,'new_tasks_started':0}))
''',JOB=job,ROOT_PATH=ACTIVE,ZIP_SHA=sha256(archive)),190)
    atomic_json(folder/'SERVER_PREPARED.json',{'at':utcnow(),'run_id':rid,**result});print(result,flush=True)


if __name__=='__main__':main()
