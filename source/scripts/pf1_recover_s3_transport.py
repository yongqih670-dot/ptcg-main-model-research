"""Bounded original-raw archival reconciliation after the actual SSH failure."""
from pathlib import Path
from datetime import datetime,timezone
import base64,copy,gzip,hashlib,json,math,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.pf1_rollouts import recover_tail
from pb2_remote_transport import bounded_rpc,render,download_archive
from pf1_recovery import callback
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118';SUPPORT=BASE/'S3-003-transport-recovery-20261118'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def main():
    began=time.monotonic();deadline=time.time()+1500;source=ROOT/'runs/20261118T073353Z_pf1-train_S3_003_2abe24';s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'] and not s['active_job'] and not h['finite_executor']
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');observation=read_json(SUPPORT/'ACTUAL_TERMINAL_SOURCE_OBSERVATION.json');assert observation['empty_cgroup'] and observation['no_active_project_service'];job='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+source.name;handle=read_json(source/'remote-job.json')
    atomic_json(SUPPORT/'SUPPORT_SCOPE.json',{'at':utcnow(),'same_original_failed_raw':source.name,'CPU_only':True,'deadline_unix':deadline,'no_new_engineering_research_or_scientific_raw':True,'original_deadlines_and_attempts_unchanged':True})
    before=SUPPORT/'before';before.mkdir(exist_ok=True)
    for path in [ROOT/'research/autonomy/state.json',ROOT/'research/autonomy/latest-continuation.json',source/'prediction-recovery/latest.json',source/'ROLLOUT_ARCHIVE_PROGRESS.json',BASE/'train-S3/ROLLOUT_MANIFEST.json']:
        target=before/(path.parent.name+'-'+path.name+'.bin')
        if not target.exists():target.write_bytes(path.read_bytes())
    def rpc(code,timeout=45,retry_safe=False):return bounded_rpc(config,code,SUPPORT,deadline,timeout,retry_safe)
    manifest_path=SUPPORT/'ORIGINAL_TERMINAL_ROLLOUT_MANIFEST.json';entry=observation['manifest'];download_archive(config,ROOT,SUPPORT,job+'/'+entry['relative_path'],manifest_path,entry,deadline,120);manifest=read_json(manifest_path);rows=manifest['objects'];assert len(rows)==543 and [r['series_id'] for r in rows]==list(range(543))
    points=observation['recent_complete_points'];binding=points[-1]['descriptor']['binding'];receive=callback(config,source,binding,deadline);lost=[False];loss_proof=[]
    def acknowledged_rpc(code,timeout=45,retry_safe=False):
        value=rpc(code,timeout,retry_safe)
        if 'PF1_IMMUTABLE_ROLLOUT_ACK_PACKET_v2' in code and not lost[0]:
            lost[0]=True;loss_proof.append({'at':utcnow(),'actual_original_full_byte_ACK_committed':value,'reply_deliberately_dropped_locally_for_recovery_regression':True});raise RuntimeError('Controlled lost reply after actual immutable ACK commit')
        return value
    for bundle in points:
        if bundle['generation']>=112:receive({'progress':{'checkpoint_bundle':{k:v for k,v in bundle.items() if k not in ('has_original_server_ACK',)},'rollout_objects':rows}},job,handle,acknowledged_rpc)
    latest_bundle={k:v for k,v in points[-1].items() if k!='has_original_server_ACK'}
    while read_json(source/'ROLLOUT_ARCHIVE_PROGRESS.json')['verified_BO3']<543:receive({'progress':{'checkpoint_bundle':latest_bundle,'rollout_objects':rows}},job,handle,acknowledged_rpc)
    assert lost[0];atomic_json(SUPPORT/'ACTUAL_LINUX_LOST_REPLY_REGRESSION.json',{'accepted':True,'event':loss_proof,'identical_packet_retried_without_duplicate_commit':True,'old_liveness_clock_not_refreshed':True})
    latest=read_json(source/'prediction-recovery/latest.json');assert latest['checkpoint_bundle']['generation']==114;full=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False);state=full['state'];old=torch.load(source/'prediction-recovery/000111/state.pt',map_location='cpu',weights_only=False)
    assert sha256(ROOT/latest['full_state']['path'])==latest_bundle['descriptor']['checkpoint_sha256'] and semantic_digest(full['model'])==semantic_digest(old['model']) and semantic_digest(full['optimizer'])==semantic_digest(old['optimizer'])
    assert state['effective_unique']==116351 and state['optimizer_steps']==770 and state['cursor']==543 and state['partial_PPO'] is None
    ids=[v for update in state['updates'] for v in update['first_epoch_successful_unique_identities']];assert len(ids)==len(set(ids))==116351 and len(state['updates'])==15 and all(u['input_complete_decisions']>=8192 for u in state['updates'][1:])
    pending=state['pending'];pending_ids=[d['PF1_unique_identity'] for d in pending];assert len(pending_ids)==len(set(pending_ids)) and not set(ids).intersection(pending_ids)
    candidate=copy.deepcopy(state);last,tail=recover_tail(ROOT,BASE/'train-S3',candidate,'S3');assert last is None and not tail and semantic_digest(candidate)==semantic_digest(state)
    source_code=render('''import pathlib,json,hashlib,base64
job=pathlib.Path(JOB);output=job/'control/research/autonomy/activations/PF1-prediction-input-20261118/train-S3';files=[]
for path in sorted(output.glob('*.json')):
 raw=path.read_bytes();assert len(raw)<8*1024*1024;files.append({'name':path.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()})
print(json.dumps({'files':files}))
''',JOB=job)
    small=rpc(source_code,65,True)['files'];originals=SUPPORT/'original-output';originals.mkdir(exist_ok=True)
    for item in small:
        raw=base64.b64decode(item.pop('base64'));assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];path=originals/item['name']
        if path.exists():assert sha256(path)==item['sha256']
        else:path.write_bytes(raw)
        canonical=BASE/'train-S3'/item['name']
        if canonical.exists() and item['name'].startswith(('series-','parity-')):assert sha256(canonical)==item['sha256']
        elif not canonical.exists():canonical.write_bytes(raw)
    atomic_json(SUPPORT/'ORIGINAL_SMALL_FILE_BINDINGS.json',small)
    start=datetime.fromisoformat(read_json(source/'config.json')['at']).timestamp();exit_seconds=datetime.strptime(observation['identity']['ExecMainExitTimestamp'],'%a %Y-%m-%d %H:%M:%S UTC').replace(tzinfo=timezone.utc).timestamp();attempt=read_json(source/'attempts.json')[0];supplement=max(0,math.ceil(exit_seconds+1-start-attempt['seconds']));assert observation['wait_counters'][0]['verified_shared_wait_seconds']==0 and attempt['verified_shared_wait_seconds']==0 and attempt['seconds']+supplement<=28800
    result={'at':utcnow(),'accepted':True,'source_run_id':source.name,'cause':'Immutable rollout ACK used a single SSH RPC and exited on connection closure; original worker then reached740s ACK reserve stop','latest_original_complete_state':latest['full_state'],'generation':114,'effective_unique':116351,'optimizer_steps':770,'version':15,'complete_BO3_cursor':543,'pending_complete_decisions':len(pending),'partial_PPO':None,'all_successful_first_epoch_unique_ids_audited':116351,'latest_head_and_Adam_same_as_last_original_local111':True,'complete_BO3_encoded_and_original_hashes_locally_verified':543,'unACKed_points112_113_114_full_bytes_returned_at_actual_now':True,'old_failure_740s_clock_history_not_rewritten':True,'actual_lost_reply_retry_passed':True,'PPO_native_feature_and_model_math_unchanged':True,'actual_terminal_identity':observation['identity'],'original_failed_seconds':attempt['seconds'],'additional_GPU_seconds_conservative_ceiling':supplement,'conservative_wall_method':'Original config UTC + original measured local wall, through systemd exit-second upper bound; at most2s conservative rounding','verified_shared_wait_seconds':0,'no_new_science_credit_from_recovery':True,'no_parent_restart':True}
    atomic_json(SUPPORT/'RECOVERY_ACCEPTED.json',result)
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'] and h['arms']['S3']['effective_unique']==172
    h['GPU_seconds_charged']+=supplement;s['budget_used']['gpu_job_wall_hours']+=supplement/3600;h['arms']['S3']={**h['arms']['S3'],'last_run_id':source.name,'raw_count':3,'complete':False,'effective_unique':116351,'optimizer_steps':770,'version':15,'BO3_cursor':543,'pending_complete_decisions':len(pending),'counted_GPU_seconds':h['arms']['S3']['counted_GPU_seconds']+attempt['counted_execution_seconds']+supplement,'forecast_valid_GPU_seconds':attempt['counted_execution_seconds']+supplement,'forecast_valid_unique':116351-172,'latest_complete_state':latest['full_state'],'recovery':ref(SUPPORT/'RECOVERY_ACCEPTED.json'),'unique_first_epoch_identities_audited':116351}
    h['source_hashes']=[{'path':r['path'],'sha256':sha256(ROOT/r['path'])} for r in h['source_hashes']];h['transport_recovery']=ref(SUPPORT/'RECOVERY_ACCEPTED.json');h['status']='S3_latest_positive_transport_recovery_accepted';elapsed=time.monotonic()-began;h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['support_costs'].append({'at':utcnow(),'kind':'same_original_S3_003_terminal_transport_recovery','seconds':elapsed,'new_raw':0,'new_science':0});s.update(current_phase='PF1_S3_LATEST_RECOVERY_READY',updated_at=utcnow());atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,current_phase=s['current_phase'],active_run_id=None,active_job_identity=None,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);print(json.dumps(result))
if __name__=='__main__':main()
