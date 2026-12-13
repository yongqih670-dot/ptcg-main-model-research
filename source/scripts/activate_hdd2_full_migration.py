"""Forward, recorded HDD2 routing activation after actual full acceptance."""
import copy
import gzip
import hashlib
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.stage_control import validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.terminal_journal import journal_terminal
from ptcg_lab.storage_profile import OLD,NEW,PROJECT


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';pp=root/'research/autonomy/policy.json'
    s=read_json(sp);p=read_json(pp)
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect existing controlled job first')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    if s['storage_migration']['status']!='preparation':raise RuntimeError('Existing migration activation must not reset')
    dest=root/'research/autonomy/activations/hdd2-full-migration-20261027'
    if dest.exists():raise RuntimeError('Existing activation transaction must be recovered, not overwritten')
    gpu=root/'runs/20261026T183141Z_hdd2-CUDA-full-restore_2cd9c7'
    cpurun=root/'runs/20261026T175701Z_hdd2-CPU-evidence-return_59042a'
    copied=root/'runs/20261026T172328Z_hdd2-lossless-copy_7d098a'
    cold=root/'runs/20261026T181940Z_tr09-incremental-original-evidence_1905c7'
    summary=root/'runs/20261026T184809Z_hdd2-verified-recovery-report_5eac7a'
    gm=read_json(gpu/'metrics.json');fresh=read_json(gpu/'fresh-process-restore.json');full=read_json(gpu/'full-restore.json')
    if (not gm.get('actual_HDD2_full_recovery_acceptance') or not gm.get('actual_verified_own_invocation_stopped')
            or gm['training_updates']!=0 or not full.get('CUDA_RNG_actually_reproduced')
            or not fresh.get('CUDA_RNG_actually_reproduced') or not fresh.get('same_device_logp_value_bit_exact')
            or len(full['two_actual_recovery_points'])!=2 or full['model_tensors']!=127 or full['optimizer_states']!=97
            or full['CPU_device_logp_max_abs']>1e-4 or full['CPU_device_value_max_abs']>2e-4):
        raise ValueError('Actual full GPU/CPU/model/optimizer/RNG/parity/stop acceptance required')
    ga=read_json(gpu/'attempts.json')
    if len(ga)!=1 or ga[0]['status']!='completed' or ga[0]['exit_code']!=0 or (gpu/'restored-training-state.pt').stat().st_size<full['two_actual_recovery_points'][-1]['checkpoint']['bytes']:
        raise ValueError('Finished controller must have verified and archived the entire actual proof state')
    if not read_json(cold/'metrics.json').get('all_files_hash_verified_and_fsynced_locally') or not read_json(cpurun/'metrics.json').get('complete'):
        raise ValueError('Complete local CPU/scientific archives required')
    sm=read_json(summary/'metrics.json');ledger=read_json(summary/'scale-ledger.json')
    if not sm.get('complete') or ledger['actual_unique_training_decisions']!=642418 or sm['remaining_original_attempts']!=1:
        raise ValueError('Actual unique volume/full source analysis or original attempt scope differs')
    if sha256(summary/'scale-ledger.json')!=sm['scale_ledger_sha256']:raise ValueError('Actual volume ledger changed')
    protected={'research/opponents/release_anchor.json':'e50ade72d159608b06745f65c3a9cf3bfbdc321de34654cda4010f48f2ccd2de',
        'research/opponents/final_holdout_v2.json':'d5131485786e65c077c30dcae67f56dc3fec975b5b87b14a99c36fca677bb6f9',
        'research/autonomy/CYCLE_REPORT_2026-10-23.md':'128846c70246094dcc72526f0460b6f0c0f2f685a294c0c2c71b19f9cd34235e'}
    if any(sha256(root/name)!=digest for name,digest in protected.items()):raise ValueError('Protected old baseline/pool/stop report changed')
    before=copy.deepcopy(s);before_policy=copy.deepcopy(p);parent=s['research_stage']['activation_receipt']
    dest.mkdir();atomic_json(dest/'policy.before.json',p);atomic_json(dest/'state.before.json',s)
    def ev(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
    receipt={'at':utcnow(),'status':'preparing','cycle_id':s['research_stage']['cycle_id'],
        'parent_activation_receipt':parent,'parent_activation_receipt_sha256':sha256(root/parent),
        'previous_policy_sha256':sha256(pp),'before_state_sha256':sha256(sp),'authority':s['storage_migration']['authority'],
        'copy_manifest':ev(copied/'full-copy-manifest.json.gz'),'actual_CPU_archive':ev(cpurun/'metrics.json'),
        'actual_CUDA_acceptance':ev(gpu/'metrics.json'),'actual_GPU_proof_state':ev(gpu/'restored-training-state.pt'),
        'full_original_science_archive':ev(cold/'metrics.json'),'full_original_recovery_report':ev(summary/'metrics.json'),
        'scale_ledger':ev(summary/'scale-ledger.json'),'protected_sha256':protected}
    atomic_json(dest/'receipt.json',receipt)
    config=read_json(gpu/'config.json');handle=read_json(gpu/'remote-job.json')['identity']
    parameters={'root':NEW,'old_root':OLD,'project_id':PROJECT,'identity':handle,'run_id':gpu.name,'lease_epoch':53,
        'full_report_sha256':sha256(gpu/'full-restore.json'),'fresh_report_sha256':sha256(gpu/'fresh-process-restore.json'),
        'authority_sha256':s['storage_migration']['authority']['sha256']}
    code='P='+repr(parameters)+'\n'+inspect.getsource(journal_terminal)+r'''
import os,pathlib,json,hashlib,subprocess,time,fcntl
root=pathlib.Path(P['root']);uid=os.getuid();old=pathlib.Path(P['old_root'])
for path in [root,old,root/'control']:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=uid:raise ValueError('Root ownership/realpath differs')
 if path==root and path.stat().st_mode&0o077:raise ValueError('New root not private')
for path in [root,old]:
 if json.loads((path/'.ptcg-owner.json').read_text())!={'project_id':P['project_id'],'uid':uid,'root':str(path)}:raise ValueError('Root marker differs')
profile=json.loads((root/'.ptcg-storage.json').read_text())
if (profile['root']!=str(root) or profile['hard_max_bytes']!=50*2**30 or profile['retained_roots']!=[str(old)]):raise ValueError('50GiB profile differs')
job=root/'jobs'/P['run_id']
for path in [root/'jobs',job,job/'identity.json',job/'full-restore.json',job/'fresh-process-restore.json']:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=uid:raise ValueError('Accepted job artifact path/owner differs')
if json.loads((job/'identity.json').read_text())!=P['identity']:raise ValueError('Exact accepted GPU job identity differs')
for name,key in [('full-restore.json','full_report_sha256'),('fresh-process-restore.json','fresh_report_sha256')]:
 if hashlib.sha256((job/name).read_bytes()).hexdigest()!=P[key]:raise ValueError('Actually accepted restore report changed')
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if boot!=P['identity']['host_boot_id']:raise ValueError('Boot changed')
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
def show(unit):
 r=subprocess.run(['systemctl','--user','show',unit,'--property=LoadState','--property=InvocationID','--property=ExecMainStartTimestampMonotonic','--property=ActiveState','--property=SubState','--property=ControlGroup'],env=env,text=True,capture_output=True,timeout=10,check=True)
 return dict(line.split('=',1) for line in r.stdout.splitlines())
props=show(P['identity']['unit'])
j=subprocess.run(['journalctl','--user','-u',P['identity']['unit'],'-n','20','--no-pager','-o','json'],env=env,text=True,capture_output=True,timeout=12,check=True)
if len(j.stdout)>256*1024:raise ValueError('Journal exceeds finite proof envelope')
proof=journal_terminal([json.loads(x) for x in j.stdout.splitlines() if x.startswith('{')],P['identity'],uid,time.time())
if props.get('ControlGroup'):raise ValueError('Accepted GPU service still has a cgroup')
directory=root/'migration-control/accepted-handoff-20261027'
if directory.exists():raise ValueError('Existing handoff must not be overwritten')
directory.mkdir(mode=0o700)
def write(path,data):
 with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
fence=root/'control/lease.json';lock=root/'control/fence.lock'
if fence.is_symlink() or lock.is_symlink() or fence.stat().st_uid!=uid or lock.stat().st_uid!=uid:raise ValueError('Fence ownership differs')
with lock.open('r+') as stream:
 fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);raw=fence.read_bytes();previous=json.loads(raw)
 if previous['lease_epoch']>=P['lease_epoch']:raise ValueError('Fenced epoch already advanced; do not reset it')
 oldprops=show(previous['unit'])
 if oldprops.get('ControlGroup') or oldprops.get('ActiveState') in ('activating','deactivating') or oldprops.get('ActiveState')=='active' and oldprops.get('SubState')!='exited':raise ValueError('Old copied fence still refers to live work')
 write(directory/'previous-fence.json',raw)
 current={'unit':P['identity']['unit'],'lease_epoch':P['lease_epoch'],'run_id':P['run_id'],'scope':'HDD2 accepted migration handoff; original accepted service is terminal'}
 data=(json.dumps(current,sort_keys=True)+'\n').encode();tmp=fence.with_name('lease.migration-incoming.json');write(tmp,data);tmp.replace(fence)
 fd=os.open(fence.parent,os.O_RDONLY|os.O_DIRECTORY);os.fsync(fd);os.close(fd)
 out={'at_unix':time.time(),'root':str(root),'uid':uid,'new_fence':current,'previous_fence_sha256':hashlib.sha256(raw).hexdigest(),
  'new_fence_sha256':hashlib.sha256(data).hexdigest(),'accepted_exact_invocation_stopped_proof':proof,'old_root_not_written':True,'no_new_service_or_training_started':True}
 write(directory/'receipt.json',(json.dumps(out,sort_keys=True)+'\n').encode())
print(json.dumps(out))
'''
    result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=40)
    if result.returncode:raise RuntimeError('Scoped private fence handoff failed: '+result.stderr[-800:])
    handoff=json.loads(result.stdout);atomic_json(dest/'server-fence-handoff.json',handoff)
    p['policy_version']='2026-10-27-v3-hdd2-50GiB-full-migration-active'
    h=p['execution']['hybrid'];h.update(storage_migration_phase='complete',canonical_project_root=NEW,
        active_project_root=NEW,old_project_root_read_only=OLD,retained_old_root_counts_toward_50GiB=True,
        actual_full_migration_acceptance=ev(gpu/'metrics.json'),
        future_storage_cadence={'status':'implemented_options_require_route_specific_actual_training_acceptance',
            'checkpoint_interval_seconds':600,'minimum_reliable_points':2,'batch_transfer_interval_seconds':600,
            'batch_transfer_trigger_bytes':2**30,'pending_warning_bytes':8*2**30,'pending_hard_bytes':12*2**30,
            'legacy_TR09_contract_not_silently_relaxed':True})
    h['shared_server_safety'].update(canonical_project_root=NEW,old_source_root_read_only=OLD,
        actual_HDD2_full_recovery_acceptance=ev(gpu/'metrics.json'))
    s['storage_migration'].update(status='complete',completed_at=utcnow(),target_accepted=True,
        all_training_blocked_until_acceptance=False,active_root=NEW,old_copy_preserved=True,
        actual_GPU_full_acceptance=ev(gpu/'metrics.json'),actual_source_full_recovery=ev(summary/'metrics.json'),
        actual_fence_handoff=ev(dest/'server-fence-handoff.json'),activation_receipt=(dest/'receipt.json').relative_to(root).as_posix())
    s['execution_target'].update(status='active',server_project_root=NEW,remote_training_admitted=True,
        route_specific_registration_attempt_time_scientific_and_code_review_gates_still_required=True)
    s['hybrid_execution'].update(server_project_root=NEW,server_workspace_hard_max_GiB=50,
        estimated_server_peak_bytes=40*2**30,remote_training_active=False,HDD2_full_recovery_acceptance=ev(gpu/'metrics.json'))
    s['shared_server_safety'].update(canonical_project_root=NEW,status='actual_HDD2_full_restore_and_stop_verified',
        new_server_install_or_training_admitted=True,old_HDD1_source_read_only=True,HDD2_actual_acceptance=ev(gpu/'metrics.json'))
    s['research_objective']=p['research_objective'];s['scale_ledger']=ev(summary/'scale-ledger.json')
    s['research_stage']['activation_receipt']=(dest/'receipt.json').relative_to(root).as_posix()
    s['research_stage']['events'].append({'at':utcnow(),'event':'HDD2_full_migration_forward_activated','old_root':OLD,'new_root':NEW,
        'hard_GiB':50,'source_GPUs_hypotheses_fees_attempts_stops_and_final_reserves_not_reset':True})
    # Finite light control/tests/config/probe work outside heavy jobs. Existing
    # heavy runs already carry measured wall fees and are never discounted.
    s['budget_used']['cpu_job_wall_hours']+=240/3600
    s.setdefault('engineering_accounting',[]).append({'at':utcnow(),'event':'HDD2_light_control_preparation_tests_and_probes_conservative_once',
        'CPU_seconds':240,'basis':'Conservative bounded control/preparation/testing/probing allowance including pending metadata work; all measured heavy fees separately retained.'})
    s.update(updated_at=utcnow(),current_phase='HDD2_MIGRATION_COMPLETE_ORIGINAL_TR09_REMAINS_UNFINISHED',
        next_action='Newroot active; no livejobs. OriginalTR09 has one unstarted originalsecond. Bind actual recovered fullpoint+numeric fixture and newroot profile, retain alloriginal7200/14400 scope and phase/holdout gates; complete training and prescribed independent screen before furtherhypothesis/volume scaling. Newasync cadence needs actualroute acceptance; no automaticbudget increase.')
    for name in ['HDD2_LOSSLESS_COLD_MIGRATION','HDD2_CUDA_FULL_RECOVERY_ACCEPTANCE','HDD2_CPU_ACCEPTANCE_EVIDENCE_ARCHIVE','TR09_FIRST_FULL_TERMINAL_ARCHIVE','HDD2_VERIFIED_RECOVERY_AND_VOLUME_REPORT']:
        s['research_stage']['engineering_tasks'][name].update(status='completed',completed_at=utcnow())
    s['research_stage']['engineering_tasks']['HDD2_ACTUAL_FULL_RECOVERY_ACCEPTANCE'].update(status='completed_checks_with_archival_controller_failures',
        actual_complete_archive=ev(cpurun/'metrics.json'),all_prior_attempt_statuses_and_fees_preserved=True)
    s['research_stage']['engineering_tasks']['TR09_FIRST_CLEAN_RECOVERY_AUDIT'].update(status='completed_checks_with_reporting_failures',
        actual_verified_report=ev(summary/'metrics.json'),all_prior_attempt_statuses_and_fees_preserved=True)
    if p['budget']!=before_policy['budget'] or p['stopping']!=before_policy['stopping']:raise ValueError('Original budgets/stopping changed')
    for name in ['champion_run_id','release_anchor_run_id','final_holdout_manifest','completed_research_runs','blocker']:
        if s[name]!=before[name]:raise ValueError('Original result/stop/anchor changed')
    for name in ['completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion','regular_raw_runs','final_raw_runs','diagnostic_hypotheses_started']:
        if s['research_stage'][name]!=before['research_stage'][name]:raise ValueError('Scientific counters reset')
    if s['research_stage']['hypotheses']!=before['research_stage']['hypotheses']:raise ValueError('Scientific attempts/hypotheses reinterpreted')
    atomic_json(pp,p);atomic_json(sp,s)
    receipt.update(status='complete',completed_at=utcnow(),policy_sha256=sha256(pp),activated_state_sha256=sha256(sp),
        source_model_and_environment_migration_accepted=True,old_copy_deleted=False,platform_goal_body_and_blocked_status_not_changed=True,
        server_fence_handoff=ev(dest/'server-fence-handoff.json'),all_original_budget_stage_attempt_failure_stops_and_final_reserves_preserved=True)
    atomic_json(dest/'receipt.json',receipt);validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    print({'activation':(dest/'receipt.json').relative_to(root).as_posix(),'active_root':NEW,'server_total_hard_GiB':50,
        'old_copy_preserved':True,'raw_research_runs':s['budget_used']['executed_research_experiments'],
        'actual_unique_trained_decisions':ledger['actual_unique_training_decisions'],'new_training_updates':0,
        'remaining_original_TR09_attempts':1,'budget':s['budget_used']})


if __name__=='__main__':main()
