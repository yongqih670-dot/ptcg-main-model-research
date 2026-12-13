"""Reuse tested same-byte transactions for a small, closed archive subset."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();run=ROOT/'runs'/a.run
    old=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/immutable-input-physical-dedup-20261110/FROZEN_SAME_BYTE_CONSOLIDATION_PLAN.json'
    plan=read_json(old);helper=ROOT/plan['helper']['path']
    if sha256(helper)!=plan['helper']['sha256']:raise ValueError('Reuse the already tested helper unchanged')
    done=set()
    for f in (ROOT/'runs/20261110T072338Z_pb1-main-bc-science-001_128771').glob('CPU-immutable-archive-support-*/ORIGINAL_REMOTE_TERMINAL.json'):
        done.update(r['sha256'] for r in read_json(f)['results'] if r.get('status')=='consolidated')
    state=read_json(ROOT/'research/autonomy/state.json')
    for prior in state['forward_phases']['PB2']['data_job_ids']:
        receipt=ROOT/'runs'/prior/'metrics.json'
        if receipt.exists():done.update(r['sha256'] for r in read_json(receipt).get('results',[]) if r.get('status')=='consolidated')
    candidates=sorted((g for b in plan['bins'] for g in b['groups'] if g['sha256'] not in done),key=lambda g:g['physical_reclaim_upper_bound_bytes']/g['planned_full_hash_work_bytes'],reverse=True)
    selected=[];freed=0
    for g in candidates:
        selected.append(g);freed+=g['physical_reclaim_upper_bound_bytes']
        if freed>=.5*2**30:break
    body={'at':utcnow(),'source_plan':{'path':old.relative_to(ROOT).as_posix(),'sha256':sha256(old)},'groups':selected,
        'maximum_hash_read_bytes_per_second':16*2**20,'maximum_seconds':1000,'all_original_paths_and_bytes_preserved':True,
        'unchanged_helper':plan['helper'],'old_four_filesystem_tests_reused':True,'new_engineering_or_training_raw':0}
    atomic_json(run/'FROZEN_CAPACITY_SUBSET.json',body)
    remote='import os,sys,time,json,signal,shutil,subprocess\nfrom pathlib import Path\n'+helper.read_text(encoding='utf-8')+'\n'
    remote+='groups='+repr(selected)+'\nrun_id='+repr(a.run)+'\n'
    remote+=r'''
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');uid=1005
assert root.resolve()==root and root.stat().st_uid==os.getuid()==uid and root.stat().st_mode&0o077==0
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':uid,'root':str(root)}
assert not subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-trial-*'],text=True,capture_output=True,timeout=10,check=True).stdout.strip()
base=root/'jobs'/run_id;assert not base.exists();base.mkdir(mode=0o700)
allowed=[root/'jobs',root/'engineering',root/'tmp/tr16-full-CPU-prepare-k__gpf9w']
started=time.monotonic();bytes_read=0;results=[];skipped=[];error=None
identity={'pid':os.getpid(),'start_ticks':Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19],'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'run_id':run_id}
def durable(name,row):
 temp=base/('.'+name+'.tmp')
 with temp.open('w') as f:json.dump(row,f);f.flush();os.fsync(f.fileno())
 os.replace(temp,base/name);fsync_dir(base)
def journal(kind,row):
 with (base/'events.jsonl').open('a') as f:f.write(json.dumps({'kind':kind,'row':row})+'\n');f.flush();os.fsync(f.fileno())
def guard():
 if time.monotonic()-started>940:raise TimeoutError('Finite same-byte maintenance closing reserve')
 if shutil.disk_usage(root).free<20*2**30+16*2**20:raise OSError('Physical reserve reached')
def pacing(amount):
 global bytes_read
 bytes_read+=amount;guard()
 delay=bytes_read/(16*2**20)-(time.monotonic()-started)
 if delay>0:time.sleep(delay)
def interrupted(signum,frame):raise TimeoutError('Owned finite support signal')
signal.signal(signal.SIGALRM,interrupted);signal.signal(signal.SIGHUP,interrupted);signal.signal(signal.SIGTERM,interrupted);signal.alarm(1000)
durable('IDENTITY.json',identity);print(json.dumps({'kind':'identity',**identity}),flush=True)
before=shutil.disk_usage(root).free
try:
 for index,original in enumerate(groups):
  guard();good=[]
  for row in original['inodes']:
   try:verify_row(root,row,allowed,uid)
   except (ValueError,OSError) as exc:skipped.append({'sha256':original['sha256'],'path':row['aliases'][0],'reason':str(exc),'all_original_bytes_untouched':True})
   else:good.append(row)
  if len(good)<2:continue
  group={**original,'inodes':good}
  result=merge_group(root,group,base/('transaction-%04d'%index),allowed,uid,pacing,guard,journal)
  results.append(result);durable('PROGRESS.json',{'identity':identity,'results':results,'skipped':skipped})
  print(json.dumps({'kind':'group_complete','group':index,'released_bytes':result.get('physical_duplicate_allocations_released',0)}),flush=True)
except BaseException as exc:error=type(exc).__name__+': '+str(exc)
finally:
 signal.alarm(0)
 final={'kind':'terminal','identity':identity,'complete':error is None,'error':error,'results':results,'skipped':skipped,
  'physical_free_before_bytes':before,'physical_free_after_bytes':shutil.disk_usage(root).free,'bytes_hashed':bytes_read,
  'released_duplicate_physical_bytes':sum(r.get('physical_duplicate_allocations_released',0) for r in results),
  'all_original_paths_full_bytes_UID_GID_modes_preserved':True,'all_current_and_old_model_optimizer_and_recovery_bytes_preserved':True,'elapsed_seconds':time.monotonic()-started}
 durable('TERMINAL.json',final);print(json.dumps(final),flush=True)
if error:sys.exit(1)
'''
    (run/'remote-source.py').write_text(remote,encoding='utf-8')
    with (run/'remote-stdout.log').open('wb') as out,(run/'remote-stderr.log').open('wb') as err:
        proc=subprocess.run(ssh_command(read_json(ROOT/'configs/pb1-main-bc-science-004.json')),input=remote.encode(),stdout=out,stderr=err,timeout=1050)
    terminals=[]
    for line in (run/'remote-stdout.log').read_text(encoding='utf-8').splitlines():
        if line.startswith('{'):
            row=json.loads(line)
            if row.get('kind')=='terminal':terminals.append(row)
    if not terminals:
        atomic_json(run/'REMOTE_RECONCILIATION_REQUIRED.json',{'at':utcnow(),'run_id':a.run,'remote_directory':'/srv/storage2/project_user/ptcg-hybrid-v3/jobs/'+a.run,'no_new_heavy_job_until_identity_and_TERMINAL_checked':True})
        raise RuntimeError('Support connection ended without terminal; reconcile the exact owned process before further work')
    atomic_json(run/'metrics.json',terminals[-1])
    print({'complete':terminals[-1]['complete'],'released_GiB':terminals[-1]['released_duplicate_physical_bytes']/2**30,'free_GiB':terminals[-1]['physical_free_after_bytes']/2**30},flush=True)
    if proc.returncode or not terminals[-1]['complete']:raise SystemExit(proc.returncode or 1)

if __name__=='__main__':main()
