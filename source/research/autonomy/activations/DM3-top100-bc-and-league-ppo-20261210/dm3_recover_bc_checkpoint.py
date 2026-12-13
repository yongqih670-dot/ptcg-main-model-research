"""Recover only the latest original positive BC state after a manual cold stop."""
import base64
import hashlib
import json
import time

from dm3_common import AUTONOMY, KEY, ROOT, STAGE, exclusive, idle, load, publish, ref, save, utcnow, verify
from dm3_seal import seal_BC
from ptcg_lab.archive_outbox import drain_available
from ptcg_lab.pb2_archive_audit import run as audit
from ptcg_lab.pb2_server_agent import DM3_AUTH
from ptcg_lab.pb2_ssh_stream import open_readonly_stream
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_environment import durable_bytes


def read_verified(stream, name):
    data = bytearray()
    while True:
        row=stream.request('read_file', {'path':name,'offset':len(data),'count':256*1024})
        block=base64.b64decode(row['base64'],validate=True)
        if (row['path']!=name or row['offset']!=len(data) or row['size']>4*2**20
                or hashlib.sha256(block).hexdigest()!=row['sha256']):
            raise ValueError('Original terminal metadata chunk changed')
        data.extend(block)
        if len(data)==row['size']:
            return bytes(data)
        if not block or len(data)>row['size']:
            raise ValueError('Original terminal metadata ended before its expected size')


def main():
    began=time.monotonic()
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        state=idle()
        phase=state['forward_phases'][KEY]
        run=state['last_run_id']
        folder=ROOT/'runs'/run
        scope=load(folder/'config.json')
        lease=load(folder/'remote-job.json')
        validate_no_unreconciled_remote(ROOT,{'remote_job':lease})
        request=folder/'DM3_COOPERATIVE_CAPACITY_PERFORMANCE_CHECKPOINT.json'
        terminal=load(verify({'path':lease['terminal_receipt_path'],'sha256':lease['terminal_receipt_sha256']}))
        exception=folder/'remote-results/payload.log'
        text=exception.read_text(encoding='utf-8')
        if (run!=phase['training_run_ids'][-1] or scope['PB2_authorization']!=DM3_AUTH
                or scope['PB2_learning_role']!='OPPONENT_BC' or scope['engineering_only']
                or not request.exists() or load(folder/'attempts.json')[0]['status']!='failed'
                or terminal['service_properties']['ControlGroup'] or terminal['service_properties']['ExecMainStatus']!='1'
                or 'pb2_cold_recovery.py' not in text or 'ControlledTrainingStop: Verified experiment stop request' not in text):
            raise ValueError('Require the original positive BC cooperative checkpoint with exact terminal cold-stop evidence')
        support=STAGE/'TERMINAL_CPU_RECOVERY'/run
        support.mkdir(parents=True,exist_ok=True)
        manifest=folder/'remote-training-manifest.json'
        raw=load(manifest)
        bound=json.loads(base64.b64decode(raw['framework_v3_manifest_base64']))
        deadline=time.time()+1650
        stream=open_readonly_stream(scope,folder/'source/ptcg_lab',support,deadline)
        names=('metrics.json','recovery-v2.json','framework-v2-cadence.jsonl','latest-exact-GPU-restore.json',
               'PB2-frozen-start-index.json',
               'framework-v3-native-manifest.json','payload-config.json','derived-inheritance.json','training-updates.json',
               'league.json','progress.json','checkpoint-commits/index.json','BC-validation-before.json',
               'manual-training-control.json','failure.json')
        try:
            attached=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':ref(manifest)['sha256'],
                'source_checker_hashes':bound['runtime_sources'],'deadline_unix':deadline})
            if not attached['attached_terminal_only'] or attached['identity']!=lease['identity']:
                raise ValueError('Bounded CPU terminal attachment differs')
            for name in names:
                path=folder/'remote-results'/name
                body=read_verified(stream,name)
                if path.exists():
                    if path.read_bytes()!=body:
                        raise ValueError('Original archived metadata differs from the terminal service')
                else:
                    durable_bytes(path,body)
            existing={}
            archive_root=folder/'online-archive'
            for path in (archive_root/run/'acks').glob('*.json'):
                ack=load(path)
                existing[ack['sha256']]={'archive_root':archive_root,'ack':ack}
            while True:
                if time.time()+30>=deadline:
                    raise TimeoutError('No additional CPU recovery work beyond the finite support deadline')
                end=drain_available(stream,archive_root,run,lease['lease_epoch'],existing,storage_codec='gzip')
                if end['pending_objects']==0:
                    break
            stream.request('close')
        finally:
            stream.close()
        remote_metrics=folder/'remote-results/metrics.json'
        metrics=load(remote_metrics)
        if (metrics['complete'] or not metrics['BC_checkpoint_complete'] or metrics['positive_supervised_optimizer_steps']<=0
                or metrics['PPO_effective_unique_credit']!=0 or load(folder/'remote-results/progress.json')['stage']!='BC_checkpointed_for_control'):
            raise ValueError('The original learner did not complete the exact cooperative BC checkpoint')
        local_metrics=folder/'metrics.json'
        if local_metrics.exists():
            if load(local_metrics)!=metrics:
                raise ValueError('Will not replace earlier immutable metrics')
        else:
            durable_bytes(local_metrics,remote_metrics.read_bytes())
        index=folder/'remote-results/recovery-v2.json'
        policy=folder/'INTERRUPTED_RECOVERY_SCOPE.json'
        if not policy.exists():
            save(policy,{'at':utcnow(),'source_run_id':run,'source_v2_index_sha256':ref(index)['sha256'],
                         'actual_original_complete_BC_checkpoint':ref(remote_metrics),
                         'original_cold_process_stop':ref(exception),'original_checkpoint_request':ref(request),
                         'next_GPU_restore_required_inline_before_any_optimizer':True})
        destination=folder/'postflight'/run
        destination.mkdir(parents=True,exist_ok=True)
        if not (destination/'metrics.json').exists():
            audit({'project_path':str(ROOT),'source_run_id':run,'latest_only':True,
                   'interrupted_CPU_only':True,'interrupted_scope':ref(policy)},destination)
        proof=load(destination/'metrics.json')
        if not proof['GPU_restore_required_inline_before_next_optimizer'] or not proof['positive_optimizer_evidence']['complete']:
            raise ValueError('The continued BC must restore the exact positive state before another update')
        sealed=seal_BC(phase,folder,scope,destination,proof,remote_metrics)
        receipt=support/'LATEST_STATE_RECOVERED.json'
        cost=time.monotonic()-began+8
        save(receipt,{'at':utcnow(),'complete':True,'original_failed_attempt_preserved':ref(folder/'attempts.json'),
                      'next_GPU_restore_inline_required':True,'sealed':sealed,'CPU_seconds':cost,
                      'initial_CPU_attachment_and_missing_origin_index_retry_seconds':8,
                      'positive_BC_steps':metrics['positive_supervised_optimizer_steps'],
                      'completed_training_BO3':metrics['complete_training_BO3'],'original_archive':ref(destination/'metrics.json')})
        state['budget_used']['cpu_job_wall_hours']+=cost/3600
        phase.setdefault('support_CPU_receipts',[]).append(ref(receipt))
        publish(state,'Exact original positive BC cursor and tails sealed; next GPU worker cold restores before any update.')
        print(ref(receipt),flush=True)


if __name__=='__main__':
    main()
