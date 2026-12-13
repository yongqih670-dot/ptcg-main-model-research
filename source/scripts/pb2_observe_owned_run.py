"""One read-only observation of the exact owned invocation, never a monitor."""
from pathlib import Path
import argparse,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from scripts.pb2_remote_transport import render

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
    run=(ROOT/'runs'/a.run).resolve();assert run.parent==ROOT/'runs'
    c=read_json(run/'config.json');lease=read_json(run/'remote-job.json');assert c['forward_phase']=='PB2'
    assert lease['run_id']==run.name and lease['identity'] and lease['host']==c['host']
    names=['progress.json','metrics.json','latest-exact-GPU-restore.json','PB2-real-input-parity.json',
        'PB2-real-full-BPTT.json','PB2-cold-next-step-comparison.json','framework-v2-cold-recovery.json',
        'recovery-v2.json','failure.json']
    script=render('''import pathlib,json,subprocess,time,os,hashlib
lease=LEASE;root=pathlib.Path(ROOT_PATH);r=root/'jobs'/lease['run_id']
assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005
assert json.loads((r/'identity.json').read_text())==lease['identity']
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();assert boot==lease['identity']['host_boot_id']
z=subprocess.run(['systemctl','--user','show',lease['unit'],'--property=ActiveState,SubState,InvocationID,ControlGroup,Result,ExecMainStatus'],capture_output=True,text=True,check=True,timeout=10)
d=dict(v.split('=',1) for v in z.stdout.splitlines() if '=' in v);assert d['InvocationID']==lease['identity']['invocation_id']
out={'properties':d,'server_unix':time.time(),'host_boot_id':boot,'files':{}}
for name in NAMES:
 p=r/name
 if p.exists():
  assert not p.is_symlink() and p.stat().st_size<=2*2**20
  raw=p.read_bytes();out['files'][name]={'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
print(json.dumps(out))
''',LEASE=lease,ROOT_PATH=c['server_project_root'],NAMES=names)
    began=time.monotonic();z=subprocess.run(ssh_command(c),input=script,text=True,encoding='utf8',capture_output=True,timeout=25)
    report={'at':utcnow(),'CPU_seconds':time.monotonic()-began,'exit_code':z.returncode,
        'observed':json.loads(z.stdout) if z.returncode==0 else z.stdout,'stderr':z.stderr,
        'CPU_accounting_pending':True,'no_state_model_optimizer_or_service_mutation':True}
    index=1
    while (run/('LIVE_OWNED_READONLY_'+str(index).zfill(3)+'.json')).exists():index+=1
    dst=run/('LIVE_OWNED_READONLY_'+str(index).zfill(3)+'.json');atomic_json(dst,report)
    print(json.dumps({'receipt':dst.relative_to(ROOT).as_posix(),'sha256':sha256(dst),**report},ensure_ascii=False),flush=True)
    if z.returncode:raise SystemExit(z.returncode)

if __name__=='__main__':main()
