"""Freeze one finite controller delivery between reconciled jobs; no launch."""
from pathlib import Path
import hashlib,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH

def freeze(root):
 root=Path(root);state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Freeze only after the current job is fully reconciled')
 from ptcg_lab.remote_lease import validate_no_unreconciled_remote
 validate_no_unreconciled_remote(root,state)
 if state['controller_thread_id']!='00000000-0000-0000-0000-fcbc2c63864c':raise ValueError('NT1 controller differs')
 paths=list((root/'ptcg_lab').glob('nt1_*.py'))+list((root/'scripts').glob('*NT1*.py'))+list((root/'scripts').glob('nt1_*.py'))
 paths += [root/name for name in ['scripts/run_experiment.py','ptcg_lab/public_agent.py','ptcg_lab/active_clock.py','ptcg_lab/server_trial.py','ptcg_lab/compact_audit.py','ptcg_lab/volume_scope.py','ptcg_lab/shared_server_safety.py','ptcg_lab/storage_profile.py','ptcg_lab/systemd_job.py','ptcg_lab/archive_outbox.py']]
 refs={p.relative_to(root).as_posix():sha256(p) for p in sorted(set(paths))}
 phase=state['forward_phases']['NT1'];refs[AUTH['path']]=AUTH['sha256'];refs[phase['protocol']['path']]=phase['protocol']['sha256']
 data={'schema':1,'authority':AUTH,'sole_controller_thread_id':state['controller_thread_id'],'files':refs,
  'finite_scope':'D0+100000 then D1+100000 first-epoch successful unique decisions; fixed24150BO3; report and stop',
  'engineering_admission_required_before_science':True,'no_automatic_retry_of_failed_case':True}
 digest=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 folder=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109';path=folder/f'FINITE_EXECUTION_SOURCE_MANIFEST-{digest[:20]}.json'
 if path.exists():
  if read_json(path)!=data:raise ValueError('Immutable finite delivery differs')
 else:atomic_json(path,data)
 ref={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
 if phase.get('finite_execution_manifest')!=ref:
  phase.setdefault('finite_execution_manifest_history',[]).append({'at':utcnow(),'previous':phase.get('finite_execution_manifest'),'next':ref})
  phase['finite_execution_manifest']=ref;atomic_json(root/'research/autonomy/state.json',state)
 return ref

if __name__=='__main__':print(json.dumps(freeze(R)))
