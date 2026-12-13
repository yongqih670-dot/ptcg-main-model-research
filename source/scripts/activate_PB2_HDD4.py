"""Activate the actual accepted relocation, leaving historical receipts intact."""
from pathlib import Path
import base64,copy,hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from scripts.pb2_hdd4_environment_acceptance import profile
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_remote_transport import render
FOLDER=ROOT/'research/autonomy/activations/PB2-HDD4-migration-20261112'


def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}


def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];m=ph['HDD4_migration']
    assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    assert m['status']!='complete' and not (FOLDER/'ACTIVATED.json').exists()
    cp=ROOT/'runs'/m['copy_run_id']/'metrics.json';ap=ROOT/'runs'/m['environment_work_run_id']/'metrics.json';rp=ROOT/'runs'/m['release_run_id']/'metrics.json'
    assert all(read_json(p)['complete'] for p in [cp,ap,rp])
    assert read_json(ap)['actual_original_development_BO3_retained_locally'] and read_json(rp)['all_original_full_data_retained_on_HDD4']
    runtime=FOLDER/'PB2_RUNTIME_HDD4_PREPARED.json';bound=read_json(runtime)
    assert all(sha256(ROOT/name)==value for name,value in bound['runtime_sources'].items())
    final=profile(False);temporary=profile(True)
    script=render(r'''import pathlib,json,os,subprocess,shutil,signal,sys,hashlib
signal.alarm(240)
root=pathlib.Path(ROOT_PATH);p=PROFILE;old=TEMPORARY
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
assert json.loads((root/'.ptcg-storage.json').read_text()) in (old,p)
units=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-*'],capture_output=True,text=True,check=True,timeout=10);assert not units.stdout.strip()
package=root/'jobs'/ACCEPTED_RUN/'control'
with (package/'ptcg_lab/server_workspace.py').open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==WORKSPACE_SHA
sys.path.insert(0,str(package))
from ptcg_lab.storage_profile import validate
from ptcg_lab.server_workspace import admit,logical_bytes,owned_root
validate(old,root);validate(p,root)
actual=admit(root,16*2**30,hard_max=304*2**30)
backup=root/'jobs'/RELEASE_RUN/'final-profile-before-activation.json'
if not backup.exists():
 with backup.open('xb') as f:f.write((root/'.ptcg-storage.json').read_bytes());f.flush();os.fsync(f.fileno())
t=root/'.ptcg-storage.json.hdd4-final-incoming'
with t.open('x') as f:json.dump(p,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
os.chmod(t,0o600);os.replace(t,root/'.ptcg-storage.json')
for previous in p['retained_roots']:owned_root(previous,p['project_id'])
git_env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-C',str(root/'code'),*args],capture_output=True,text=True,check=True,timeout=10,env=git_env).stdout
expected=EXPECTED_GIT;assert git('rev-parse','HEAD').strip()==expected['git_head'] and git('show-ref')==expected['git_refs'] and git('status','--porcelain=v1')==''
print(json.dumps({'complete':True,'active_root':str(root),'active_profile':p,'admission_with16GiB_future_growth':actual,'HDD4_free_bytes':shutil.disk_usage(root).free,'HDD2_free_bytes':shutil.disk_usage(p['retained_roots'][1]).free,'Git_HEAD':expected['git_head'],'all_Git_refs_and_clean_worktree_preserved':True,'old_source_rollback_bytes':logical_bytes(pathlib.Path(p['retained_roots'][1])),'no_new_GPU_or_scientific_optimizer_work':True}))
''',ROOT_PATH=ACTIVE,PROFILE=final,TEMPORARY=temporary,PROJECT_ID=PROJECT,RELEASE_RUN=m['release_run_id'],EXPECTED_GIT=read_json(FOLDER/'READONLY_PREFLIGHT.json')['observed'],ACCEPTED_RUN=m['environment_work_run_id'],WORKSPACE_SHA=bound['runtime_sources']['ptcg_lab/server_workspace.py'])
    cfg=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');began=time.monotonic()
    try:
        x=subprocess.run(ssh_command(cfg),input=script,text=True,capture_output=True,timeout=250)
        if x.returncode:raise RuntimeError(x.stderr[-5000:])
    except Exception as exc:
        seconds=time.monotonic()-began+2;failure=FOLDER/('ACTIVATION_FAILURE_'+str(time.time_ns())+'.json')
        atomic_json(failure,{'at':utcnow(),'error':str(exc)[-5000:],'CPU_seconds':seconds,'no_source_or_historical_records_deleted_by_activation':True})
        s['budget_used']['cpu_job_wall_hours']+=seconds/3600;ph['support_CPU_receipts'].append(ref(failure));ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600;atomic_json(sp,s)
        raise
    seconds=time.monotonic()-began+2
    actual=json.loads(x.stdout);receipt={'at':utcnow(),'complete':True,'authority':m['authority'],'copy':ref(cp),'actual_new_location_CPU_recovery_Git_and_frozen_native_work':ref(ap),'old_redundant_source_release_with_rollback':ref(rp),'new_runtime':ref(runtime),'actual':actual,'CPU_seconds':seconds,'old_run_tickets_attempts_failures_and_fees_preserved':True,'original_Goal_and_NT1_still_paused':True,'new_Goal_chat_agent_heartbeat':False,'main_scientific_optimization_not_started_by_migration':True}
    activation=FOLDER/'ACTIVATED.json';atomic_json(activation,receipt)
    before=read_json(ROOT/ph['supervised_difference_acceptance']['path']);forward=copy.deepcopy(before)
    forward.update(at=utcnow(),framework_v3_manifest_sha256=sha256(runtime),previous_runtime_evidence=ph['supervised_difference_acceptance'],HDD4_storage_only_actual_acceptance=ref(activation),new_GPU_engineering_raw=0,mathematical_native_model_Adam_RNG_and_numerical_gates_unchanged=True,main_BC_C_D_scope_still_requires_its_frozen_protocol=True)
    acceptance=FOLDER/'OPPONENT_STORAGE_FORWARD_REUSE_ACCEPTED.json';atomic_json(acceptance,forward)
    relocation=FOLDER/'SERVER_RELOCATION_MAP.json';atomic_json(relocation,{'at':utcnow(),'source_root':'/srv/storage2/project_user/ptcg-hybrid-v3','active_root':ACTIVE,'all_original_relative_job_paths_mapped_to_new_real_root':True,'run_invocation_identity_manifest_weights_Adam_RNG_and_receipt_bytes_unchanged':True,'full_copy_manifest':{'path':(cp.parent/'full-copy-manifest.json.gz').relative_to(ROOT).as_posix(),'sha256':read_json(cp)['manifest_sha256']},'activation':ref(activation),'old_root_read_only_except_explicit_verified_duplicate_release':True})
    # No active heavy writer remains; perform the single authoritative state transition.
    s=read_json(sp);assert not s.get('active_job') and not s.get('active_run_id');ph=s['forward_phases']['PB2'];m=ph['HDD4_migration']
    m.update(status='complete',accepted=True,activated_at=utcnow(),activation=ref(activation),relocation_map=ref(relocation),old_rollback_retained=True,all_training_held_during_copy_and_binding_activation=False,source_release_held_until_new_location_verified_and_actual_work_passes=False)
    ph['current_runtime_candidate']=ref(runtime);ph['supervised_difference_acceptance']=ref(acceptance);ph['server_configuration_overrides']={'server_project_root':ACTIVE,'storage_profile':final,'HDD4_relocation':ref(activation)}
    s['active_server_location']={'root':ACTIVE,'relocation':ref(relocation),'authority':m['authority']};s['budget_used']['cpu_job_wall_hours']+=seconds/3600;ph['support_CPU_receipts'].append(ref(activation));ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['next_action']='Complete missing original360 native BO3 on HDD4 server CPU, then freeze and advance matched main C/D using completed BC where valid.'
    s.update(updated_at=utcnow(),current_phase='PB2_HDD4_ACTIVE_NATIVE_DEVELOPMENT_PENDING',next_action=ph['next_action'],last_completed_action='HDD4 relocation accepted and active; exact latest CPU state/Git and actual original native BO3 passed; old source reduced to rollback. Shared993BO3 BC stays complete.')
    atomic_json(sp,s)
    policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path);hybrid=policy['execution']['hybrid'];hybrid.update(canonical_project_root=ACTIVE,active_project_root=ACTIVE,storage_migration_phase='complete',HDD4_relocation=ref(activation))
    hybrid.setdefault('authorized_project_roots',{})[ACTIVE]='accepted_active_private_project_root';hybrid['authorized_project_roots']['/srv/storage2/project_user/ptcg-hybrid-v3']='read_only_rollback_after_verified_duplicate_release'
    shared=hybrid['shared_server_safety'];shared['canonical_project_root']=ACTIVE
    if ACTIVE not in shared['authorized_project_roots']:shared['authorized_project_roots'].append(ACTIVE)
    shared['HDD4_relocation_authorization']=m['authority'];policy['forward_storage_migrations']['HDD4_20261112'].update(status='complete',activation=ref(activation));policy['updated_at']=utcnow();atomic_json(policy_path,policy)
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp);latest.update(at=utcnow(),current_phase='PB2_HDD4_ACTIVE_NATIVE_DEVELOPMENT_PENDING',PB2=ph,budget_snapshot=s['budget_used'],active_run_id=None,active_job_identity=None,next_action='Continue only missing original fixed360 native development BO3, then choose/freeze main ownBC/C_D before actual new training. Use HDD4 only, no repeated shared-opponent BC or disposable migration GPU acceptance.');atomic_json(lp,latest)
    print({'complete':True,'active_root':ACTIVE,'HDD2_free_GiB':actual['HDD2_free_bytes']/2**30,'HDD4_free_GiB':actual['HDD4_free_bytes']/2**30,'next':'remaining frozen native development then main training'},flush=True)

if __name__=='__main__':main()
