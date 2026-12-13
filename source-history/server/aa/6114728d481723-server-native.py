import pathlib,sys,os,json,zipfile
job=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3/jobs/20261112T164734Z_pb2-native_hdd4_05efe3');control=job/'control';sys.path.insert(0,str(control));os.chdir(control)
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
