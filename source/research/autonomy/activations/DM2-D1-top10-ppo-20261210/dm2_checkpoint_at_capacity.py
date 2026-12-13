"""Request the owned PB2 writer's cooperative checkpoint at the signed warning."""
import argparse
import json
import subprocess

from dm2_common import AUTONOMY, KEY, OWNER, ROOT, load, ref, save, utcnow
from ptcg_lab.pb2_server_agent import DM2_AUTH
from scripts.ptcg_ssh_transfer import approved_ssh_command


def main(run_id):
    state = load(AUTONOMY/"state.json")
    phase = state["forward_phases"][KEY]
    if (state["controller_thread_id"]!=OWNER or state["active_run_id"]!=run_id
            or phase["training_run_ids"][-1]!=run_id):
        raise ValueError("Only the DM2 controller's current scientific run can checkpoint")
    run = ROOT/"runs"/run_id
    configuration = load(run/"config.json")
    lease = load(run/"remote-job.json")
    if (configuration.get("PB2_authorization")!=DM2_AUTH or configuration["engineering_only"]
            or lease["run_id"]!=run_id or lease["identity"]["unit"]!=lease["unit"]):
        raise ValueError("Current DM2 scope or exact service identity changed")
    intent = {
        "run_id":run_id,"unit":lease["unit"],"lease_epoch":lease["lease_epoch"],
        "identity":lease["identity"],"manifest_sha256":ref(run/"remote-training-manifest.json")["sha256"],
        "hard_max_bytes":configuration["AC1_capacity"]["hard_max_bytes"],
    }
    code = "P="+repr(intent)+"\n"+r'''
import hashlib,json,os,signal,subprocess,time
from pathlib import Path
signal.alarm(30)
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
job=root/'jobs'/P['run_id']
for path in (root,root/'jobs',job):
 if path.resolve()!=path or path.stat().st_uid!=os.getuid() or os.getuid()!=1005:
  raise ValueError('Unowned or linked DM2 directory')
def owned_file(name):
 path=job/name
 if path.resolve()!=path or not path.is_file() or path.stat().st_uid!=os.getuid():
  raise ValueError('Unowned or linked evidence: '+name)
 return path
manifest=owned_file('training-manifest.raw.json').read_bytes()
if (hashlib.sha256(manifest).hexdigest()!=P['manifest_sha256']
    or json.loads(owned_file('identity.json').read_bytes())!=P['identity']
    or not json.loads(manifest)['cooperative_resource_control']):
 raise ValueError('DM2 remote manifest or cooperative identity changed')
ticket=json.loads(owned_file('ticket.json').read_bytes())
if (ticket['run_id'],ticket['lease_epoch'],ticket['workspace_hard_max_bytes'])!=(P['run_id'],P['lease_epoch'],P['hard_max_bytes']):
 raise ValueError('DM2 run, lease, or logical limit changed')
current=subprocess.check_output(['systemctl','--user','show',P['unit'],'--no-pager','-p',
 'InvocationID,ActiveState,SubState,MainPID,ControlGroup'],text=True,timeout=8)
props=dict(x.split('=',1) for x in current.splitlines() if '=' in x)
if props['InvocationID']!=P['identity']['invocation_id'] or props['ActiveState']!='active':
 raise ValueError('The exact DM2 invocation is not active')
sample_path=owned_file('resources.json')
sample_raw=sample_path.read_bytes()
sample=json.loads(sample_raw)
capacity=sample['capacity']
gib=2**30
if (time.time()-sample_path.stat().st_mtime>60 or capacity['hard_max_bytes']!=P['hard_max_bytes']
    or capacity['free_reserve_bytes']!=20*gib or capacity['free_bytes']<20*gib
    or not P['hard_max_bytes']-2*gib<=capacity['workspace_bytes']<P['hard_max_bytes']):
 raise ValueError('Fresh measured capacity does not cross the signed warning')
path=job/'manual-training-control.json'
if path.is_symlink():
 raise ValueError('A linked control file cannot be changed')
old=json.loads(owned_file(path.name).read_bytes()) if path.exists() else None
if old and (old['run_id'],old['lease_epoch'])!=(P['run_id'],P['lease_epoch']):
 raise ValueError('Control file is from another invocation')
if old and old['command']=='stop':
 raise ValueError('An exact checkpoint request is already in flight')
row={'run_id':P['run_id'],'lease_epoch':P['lease_epoch'],'sequence':old['sequence']+1 if old else 0,
     'command':'stop','reason':'DM2 measured logical storage warning; cooperative segment boundary before hard limit'}
tmp=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
with tmp.open('x') as stream:
 json.dump(row,stream)
 stream.flush()
 os.fsync(stream.fileno())
tmp.replace(path)
print(json.dumps({'capacity':capacity,'resource_sample_sha256':hashlib.sha256(sample_raw).hexdigest(),
                  'properties':props,'control':row}))
'''
    result = subprocess.run(approved_ssh_command(configuration),input=code,text=True,encoding="utf-8",
                            capture_output=True,timeout=38,check=True)
    receipt = run/"DM2_LOGICAL_STORAGE_CHECKPOINT_REQUEST.json"
    save(receipt,{"at":utcnow(),"intent":intent,"remote":json.loads(result.stdout)})
    print(ref(receipt),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",required=True)
    main(parser.parse_args().run)
