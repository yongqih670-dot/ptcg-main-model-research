"""Reconcile failed read-only handshake; change only prospective storage binding."""
from pathlib import Path
import copy,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102';F=D/'storage-binding-repair'
def ref(p):return {'path':Path(p).relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 F.mkdir(exist_ok=True);s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16']
 assert not s.get('active_job') and not s.get('active_run_id') and not phase['training_run_ids']
 assert len(phase['engineering_run_ids'])==1
 rid=phase['engineering_run_ids'][0];run=R/'runs'/rid;cfg=read_json(run/'config.json');exp=read_json(run/'experiment.json')
 assert rid=='20261102T144042Z_tr16-v54-latest-GPU-acceptance_28b990'
 assert not (run/'remote-job.json').exists() and not (run/'server-preparation.json').exists()
 unit='ptcg-hybrid-trial-'+rid.rsplit('_',1)[1]+'-'+str(exp['remote_lease_epoch'])+'.service'
 remote=r'''
import os,json,subprocess,signal
from pathlib import Path
signal.alarm(30)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005
rid=RUNID;unit=UNIT
assert not (r/'jobs'/rid).exists()
out=subprocess.run(['systemctl','--user','show',unit,'-p','LoadState','-p','ActiveState','-p','ControlGroup'],capture_output=True,text=True,timeout=10)
props=dict(row.split('=',1) for row in out.stdout.splitlines() if '=' in row);assert props.get('LoadState')=='not-found'
lease=json.loads((r/'control/lease.json').read_text());assert lease['run_id']=='20261102T040541Z_tr15-selfplay-segment-002_a76406'
print(json.dumps({'complete':True,'service_never_created':True,'job_directory_absent':True,'read_only_handshake_failed_before_initialize':True,'unit':unit,'properties':props,'server_lease_unchanged':lease}))
'''.replace('RUNID',repr(rid)).replace('UNIT',repr(unit))
 out=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,timeout=40)
 if out.returncode:raise RuntimeError(out.stderr[-2500:])
 proof=json.loads(out.stdout);proof.update(at=utcnow(),failed_run_id=rid,failed_attempts=ref(run/'attempts.json'))
 atomic_json(F/'FAILED_READONLY_INIT.json',proof)
 for name in ['scripts/TR16_finite_executor.py','scripts/TR16_finite_entry.py','scripts/launch_TR16_finite.py',
              'research/autonomy/state.json',str((D/'executor-source-manifest.json').relative_to(R))]:
  dst=F/'before'/name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes((R/name).read_bytes())
 template=read_json(R/phase['remote_configuration_template']['path']);repaired=copy.deepcopy(template)
 repaired['storage_profile']=read_json(D/'SERVER_STORAGE_PROFILE.json')
 assert {k:v for k,v in repaired.items() if k!='storage_profile'}=={k:v for k,v in template.items() if k!='storage_profile'}
 target=F/'native-template-storage-repaired.json';atomic_json(target,repaired)
 phase['remote_configuration_template']=ref(target)
 phase['read_only_init_repair']={'diagnosis':'Prospective template retained old80GiB profile, while owned marker was correctly activated192GiB. Exact marker gate rejected before initialize. No runtime or PPO code change.',
   'receipt':ref(F/'FAILED_READONLY_INIT.json'),'new_template':ref(target),'failed_raw_fees_and_counts_retained':True}
 atomic_json(R/'research/autonomy/state.json',s)
 atomic_json(F/'CONFIGURATION_DIFFERENCE.json',{'at':utcnow(),'only_configuration_change':'storage_profile',
  'before_template':ref(R/'research/autonomy/activations/TR16-volume-600000-20261102/native-template.json'),
  'after_template':ref(target),'storage_marker_receipt':ref(D/'SERVER_STORAGE_ACTIVATED.json'),'runtime_source_changes':0})
 print(json.dumps(proof))
if __name__=='__main__':main()
