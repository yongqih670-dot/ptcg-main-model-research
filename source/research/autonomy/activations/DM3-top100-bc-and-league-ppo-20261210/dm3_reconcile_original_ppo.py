"""Account for and seal the originally started PPO ticket after SSH recovery."""
import base64
import json
import time

from dm3_common import AUTONOMY, KEY, ROOT, exclusive, idle, load, publish, ref, save, utcnow, verify
from dm3_recover_bc_checkpoint import read_verified
from dm3_seal import archive, seal_PPO
from ptcg_lab.pb2_server import trial_outcome
from ptcg_lab.pb2_ssh_stream import open_readonly_stream
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_environment import durable_bytes
from ptcg_lab.systemd_job import identity, terminal


RESULT_FILES = ('trial-metrics.json', 'metrics.json', 'recovery-v2.json', 'framework-v2-cadence.jsonl',
                'framework-v2-cold-recovery.json', 'latest-exact-GPU-restore.json', 'complete-inherited-state-restore.json',
                'DM3-own-deck-binding.json', 'active-clock-server.json', 'derived-inheritance.json',
                'payload-config.json', 'training-updates.json', 'league.json', 'progress.json',
                'framework-v3-native-manifest.json', 'checkpoint-commits/index.json', 'phase-timing-train.json',
                'PB2-real-input-parity.json')
STOP_FILES = tuple(name for name in RESULT_FILES if name not in ('trial-metrics.json', 'framework-v2-cold-recovery.json'))


def collect(config, folder, lease, folder_support, names):
    manifest_path = folder/'remote-training-manifest.json'
    manifest = load(manifest_path)
    bound = json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']))
    deadline = time.time()+1500
    stream = open_readonly_stream(config,folder/'source/ptcg_lab',folder_support,deadline)
    try:
        response = stream.request('attach_terminal',{'lease':lease,'manifest_sha256':ref(manifest_path)['sha256'],
            'source_checker_hashes':bound['runtime_sources'],'deadline_unix':deadline})
        if not response['attached_terminal_only'] or response['identity']!=lease['identity']:
            raise ValueError('Original terminal metadata source differs')
        for name in names:
            body = read_verified(stream,name)
            path = folder/'remote-results'/('payload.log' if name == 'logs/payload.log' else name)
            if path.exists():
                if path.read_bytes()!=body:
                    raise ValueError(f'Prior archived terminal metadata changed for {name}')
            else:
                durable_bytes(path,body)
        clock = load(folder/'remote-results/active-clock-server.json')
        for item in clock.get('wait_records',[]):
            path = folder/'remote-results'/item['path']
            if not path.exists():
                durable_bytes(path,read_verified(stream,item['path']),item['sha256'])
            verify({'path':path.relative_to(ROOT).as_posix(),'sha256':item['sha256']})
        stream.request('close')
    finally:
        stream.close()
    return clock, manifest['active_clock_scope']


def reconcile():
    began = time.monotonic()
    state = idle()
    phase = state['forward_phases'][KEY]
    run = phase['training_run_ids'][-1]
    folder = ROOT/'runs'/run
    record = folder/'same-invocation-receiver'/'TERMINAL_AND_DRAINED.json'
    recovered = load(record)
    lease, status = recovered['lease'], recovered['status']
    props, boot = status['service_properties'], status['host_boot_id']
    original = load(folder/'remote-job.json')
    if (state['last_run_id']!=run or not status['terminal'] or not terminal(props) or props['ControlGroup']
            or identity(props,boot)!=lease['identity'] or lease['identity']!=status['identity']
            or any(lease[k]!=original[k] for k in ('run_id','unit','attempt','lease_epoch','deadline_unix'))):
        raise ValueError('Exact original service and drained terminal cgroup required')
    config = load(folder/'config.json')
    stop_request = folder/'DM3_USER_CLEAR_COOPERATIVE_STOP.json'
    user_stop = stop_request.exists()
    outcome = 'user_control_checkpoint' if user_stop else trial_outcome('derived_scientific',status['trial-metrics.json'],props)
    charge_path = folder/'SAME_INVOCATION_GPU_CPU_RECONCILIATION.json'
    if phase.get('original_PPO_transport_reconciliation'):
        raise ValueError('Original recovered ticket is already accounted')
    fresh_terminal = folder/'remote-terminal.json'
    if not fresh_terminal.exists():
        durable_bytes(folder/'ORIGINAL_UNBOUND_REMOTE_INTENT.json',(folder/'remote-job.json').read_bytes())
        save(fresh_terminal,{**lease,'at':utcnow(),'host_boot_id':boot,'server_unix':status['server_unix'],
                             'service_properties':props,'reconnected_outcome':outcome,'original_receiver_terminal':ref(record)})
    terminal_ref = ref(fresh_terminal)
    completed = {**lease,'actual_gpu_start_probe':status['gpu-start-probe.json'],
                 'terminal_receipt_path':terminal_ref['path'],'terminal_receipt_sha256':terminal_ref['sha256']}
    validate_no_unreconciled_remote(ROOT,{'remote_job':completed})
    save(folder/'remote-job.json',completed)
    state['remote_job']=completed
    support=folder/'terminal-reconciliation'
    support.mkdir(exist_ok=True)
    if user_stop:
        progress = status['progress.json']
        names = STOP_FILES + ('logs/payload.log', 'manual-training-control.json')
        if progress['unfinished_BO3_excluded']:
            names += ('inflight.json',)
    else:
        names = RESULT_FILES
    clock, scope = collect(config,folder,completed,support,names)
    if ((clock['run_id'],clock['lease_epoch'])!=(run,lease['lease_epoch']) or clock.get('failure')
            or abs(clock['gross_seconds']-clock['verified_wait_seconds']-clock['counted_execution_seconds'])>0.05
            or clock['hard_deadline_unix']!=scope['hard_deadline_unix']):
        raise ValueError('Verified execution and wait clock do not reconcile')
    attempts = load(folder/'attempts.json')
    if len(attempts)!=1 or attempts[0]['status']!='failed':
        raise ValueError('Preserve and reconcile the original failed local wrapper attempt')
    originally_booked=attempts[0]['counted_execution_seconds']
    supplemental_GPU=max(0,clock['counted_execution_seconds']-originally_booked)
    if user_stop:
        from ptcg_lab.pb2_archive_audit import run as audit
        metrics = load(folder/'remote-results/metrics.json')
        save(folder/'metrics.json',metrics)
        results = folder/'remote-results'
        files = {name: ref(results/name) for name in ('metrics.json', 'progress.json', 'manual-training-control.json', 'payload.log')}
        if progress['unfinished_BO3_excluded']:
            files['inflight.json'] = ref(results/'inflight.json')
        boundary = folder/'DM3_USER_STOP_CPU_ARCHIVE_SCOPE.json'
        save(boundary, {'at':utcnow(),'source_run_id':run,'terminal':terminal_ref,'user_stop_request':ref(stop_request),
                        'original_files':files,'source_v2_index_sha256':ref(results/'recovery-v2.json')['sha256'],
                        'original_runtime_unchanged':config['framework_v3_manifest'],
                        'next_GPU_restore_required_inline_before_any_optimizer':True})
        audit_path = folder/'postflight'/run
        audit_path.mkdir(parents=True,exist_ok=True)
        audit({'project_path':str(ROOT),'source_run_id':run,'latest_only':True,'interrupted_CPU_only':True,
               'interrupted_scope':ref(boundary),'DM3_user_stop_reconciliation':True},audit_path)
        proof = load(audit_path/'metrics.json')
        if not proof['complete'] or not proof['positive_optimizer_evidence']['complete'] or proof['endpoint_model']:
            raise ValueError('User stop must preserve the complete original unfinished checkpoint only')
        saved = folder/'DM3_STOPPED_SCIENTIFIC_CHECKPOINT.json'
        save(saved, {'at':utcnow(),'source_run_id':run,'actual_effective_unique':proof['actual_unique'],
                     'stage_new_effective_unique':proof['actual_unique']-98389,'stage_PPO_updates':proof['new_PPO_updates']-12,
                     'pending_complete_learner_decisions':proof['latest_pending_decisions'],'latest_point':proof['latest_point'],
                     'full_CPU_archive_proof':ref(audit_path/'metrics.json'),'terminal':terminal_ref,'cold_GPU_after_stop':False})
        scientific = ref(saved)
        phase['arms']['D'].update(latest_scientific_source=run,latest_state_seal=scientific,
                                  actual_effective_unique=proof['actual_unique'],training_finished=False,
                                  latest_archive_catalog=ref(audit_path/'verified-archive-catalog.json'))
        phase.update(status='stopped_by_user',scientific_training_admitted=False)
    else:
        metrics = load(folder/'remote-results/trial-metrics.json')
        if metrics!=status['trial-metrics.json']:
            raise ValueError('Original terminal PPO trial metrics changed')
        metrics.update(remote_manifest_sha256=ref(folder/'remote-training-manifest.json')['sha256'],
                       final_service_identity=lease['identity'],controlled_outcome=outcome,engineering_only=False)
        save(folder/'metrics.json',metrics)
        audit_path, proof = archive(config,folder,None)
        scientific = seal_PPO(phase,folder,config,audit_path,proof)
    supplemental_CPU=max(0,status['server_unix']-scope['job_started_unix']-clock['gross_seconds'])+time.monotonic()-began
    state['budget_used']['gpu_job_wall_hours']+=supplemental_GPU/3600
    state['budget_used']['cpu_job_wall_hours']+=supplemental_CPU/3600
    save(charge_path,{'at':utcnow(),'same_original_ticket':run,'original_failed_attempt':ref(folder/'attempts.json'),
        'original_local_timeout':ref(folder/'terminal-reconciliation-failure.json'),'remote_terminal':terminal_ref,
        'original_full_clock':ref(folder/'remote-results/active-clock-server.json'),
        'original_GPU_seconds_booked':originally_booked,'supplemental_GPU_seconds':supplemental_GPU,
        'supplemental_CPU_seconds':supplemental_CPU,'original_terminal_GPU_gross_wall_seconds':clock['gross_seconds'],
        'original_terminal_verified_wait_seconds':clock['verified_wait_seconds'],
        'sealed_original_scientific_state':scientific,'new_remote_tickets':0})
    phase['original_PPO_transport_reconciliation']=ref(charge_path)
    phase.setdefault('support_CPU_receipts',[]).append(ref(charge_path))
    message = ('User cleared the DM3 goal. Original GPU service stopped and its two recovery points are archived.'
               if user_stop else 'Recovered and accounted for the original DM3 PPO invocation and exact state.')
    publish(state,message)
    print(ref(charge_path),flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        reconcile()
