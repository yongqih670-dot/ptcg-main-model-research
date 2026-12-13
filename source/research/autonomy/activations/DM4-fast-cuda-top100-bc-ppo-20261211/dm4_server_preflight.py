"""Read only the owned server and the exact terminal DM3 inputs."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from dm4_activate import PARENT_RUN, ROOT, STAGE, load, save
from scripts.ptcg_ssh_transfer import approved_ssh_command


REMOTE = r'''
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
root=Path(parameters['root']); source=root/'jobs'/parameters['run']; control=source/'control'
sys.path.insert(0,str(control))
from ptcg_lab.server_workspace import owned_root, inside, observed_bytes
from ptcg_lab.storage_profile import load
from ptcg_lab import systemd_job as manager
from ptcg_lab.shared_capacity import host_snapshot
def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
root=owned_root(root,parameters['project']);source=inside(root,source);control=inside(source,control)
properties=manager.inspect_service(parameters['identity']['unit'])
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if not manager.terminal(properties) or manager.identity(properties,boot)!=parameters['identity']:
    raise ValueError('The exact DM3 parent service is not verified terminal')
if sha(source/'recovery-v2.json')!=parameters['index_sha256']:
    raise ValueError('Parent index differs')
if sha(source/'training-manifest.raw.json')!=parameters['manifest_sha256']:
    raise ValueError('Parent manifest differs')
engine=source/'engine-manifest.json'
actor_candidates=[source/'model.pt', *(source/ref['path'] for ref in parameters['references'] if ref['sha256']==parameters['model_sha256'])]
actor=next(str(p) for p in actor_candidates if p.is_file() and sha(p)==parameters['model_sha256'])
hits={}
for spec in parameters['specs']:
    hits[spec['id']]={name: sha(inside(control,control/spec['path']/name)) for name in spec['files']}
    if hits[spec['id']]!=spec['files']:raise ValueError('Frozen opponent differs: '+spec['id'])
light=load(root)
used,retained,_=observed_bytes(root,light,completion_cache=True,dm3_census=True)
running=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--plain','--no-legend','ptcg-hybrid-*'],
                       capture_output=True,text=True,check=True,timeout=12,env=manager.user_manager_environment()).stdout.strip()
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
apps=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
print(json.dumps({'parent':str(source),'boot':boot,'parent_properties':properties,'control':str(control),'endpoint_model':actor,
    'engine_sha256':sha(engine),'engine_available':[str(i) for i in json.loads(engine.read_text())['files']],
    'resources':host_snapshot(),'gpu':[r for r in gpu.splitlines() if r.split(',')[0].strip() in ('4','5','6','7')],
    'GPU_devices_with_compute_processes':sorted({r.split(',')[0].strip() for r in apps.splitlines() if ',' in r}),
    'own_running_services':running,'owned_free_bytes':shutil.disk_usage(root).free,'owned_logical_bytes':used,
    'retained_logical_bytes':retained,'fixed_opponents_verified':len(hits),'retained_roots':light['retained_roots'],
    'original_source_counts':{name:sum(1 for p in (control/name).rglob('*') if p.is_file()) for name in ('ptcg_lab','agents','data','research')},
    'at_unix':time.time()},sort_keys=True))
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--final',action='store_true')
    args=parser.parse_args()
    run = ROOT/'runs'/PARENT_RUN
    original = load(run/'config.json')
    seal = load(run/'SCIENTIFIC_PPO_STATE_SEALED.json')
    proof = load(ROOT/seal['full_CPU_archive_proof']['path'])
    protocol = load(STAGE/'FROZEN_PROTOCOL.json')
    parameters = {'root':original['server_project_root'],'project':original['project_id'],'run':PARENT_RUN,
        'identity':load(run/'remote-job.json')['identity'],'manifest_sha256':load(run/'metrics.json')['remote_manifest_sha256'],
        'index_sha256':proof['source_v2_index_sha256'],'model_sha256':seal['export']['model']['sha256'],
        'references':seal['latest_point']['references'],'specs':[{k:v for k,v in row.items() if k in ('id','path','files')}
                                                              for row in protocol['fixed_opponents']]}
    request='parameters = '+repr(parameters)+'\n'+REMOTE
    finished=subprocess.run(approved_ssh_command(original),input=request.encode(),capture_output=True,timeout=135,check=False)
    if finished.returncode:
        raise RuntimeError(finished.stderr.decode(errors='replace')[-5000:])
    output=json.loads(finished.stdout)
    if args.final and output['own_running_services']:
        raise RuntimeError('An owned project service is still running at DM4 conclusion')
    save(STAGE/('DM4_SERVER_FINAL_IDLE.json' if args.final else 'DM4_SERVER_PREFLIGHT.json'),output)
    print(json.dumps(output,ensure_ascii=True),flush=True)


if __name__=='__main__':
    main()
