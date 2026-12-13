"""Preserve the original S4 raw and reconcile its missing local controller."""
from pathlib import Path
from datetime import datetime,timezone
import base64,copy,hashlib,json,math,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import psutil,torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.pf1_rollouts import recover_tail
from pb2_remote_transport import bounded_rpc,render,download_archive
from pf1_recovery import callback
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118';SUPPORT=BASE/'S4-002-controller-recovery-20261119'
RID='20261119T031552Z_pf1-train_S4_002_1a0e55'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}

def main():
    began=time.monotonic();deadline=time.time()+1500;source=ROOT/'runs'/RID;s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];obs=read_json(SUPPORT/'ACTUAL_TERMINAL_SOURCE_OBSERVATION.json');assert s['active_run_id']==RID and obs['empty_cgroup'] and obs['no_active_project_service'] and not (source/'attempts.json').exists()
    lock=ROOT/'research/autonomy/job.lock';assert read_json(lock)==s['active_job']
    for actor in [s['active_job'],h['finite_executor'],read_json(source/'process.json')]:
        try:assert abs(psutil.Process(actor.get('pid',actor.get('child_pid'))).create_time()-actor['created'])>.01,'Original controller still alive'
        except psutil.NoSuchProcess:pass
    before=SUPPORT/'before';before.mkdir(exist_ok=True)
    for path in [ROOT/'research/autonomy/state.json',ROOT/'research/autonomy/latest-continuation.json',lock,source/'prediction-recovery/latest.json',BASE/'train-S4/ROLLOUT_MANIFEST.json']:
        target=before/(path.parent.name+'-'+path.name+'.bin');assert not target.exists();target.write_bytes(path.read_bytes())
    atomic_json(SUPPORT/'SUPPORT_SCOPE.json',{'at':utcnow(),'same_original_raw':RID,'CPU_only':True,'deadline_unix':deadline,'new_raw':0,'new_science':0,'original_local_exit_code_unknown':True,'no_change_to_model_PPO_native_precision_or_hard_protections':True})
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True};job='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+RID;handle=read_json(source/'remote-job.json')
    def rpc(code,timeout=45,retry_safe=False):return bounded_rpc(config,code,SUPPORT,deadline,timeout,retry_safe)
    entry=obs['manifest'];manifest=SUPPORT/'ORIGINAL_TERMINAL_ROLLOUT_MANIFEST.json';download_archive(config,ROOT,SUPPORT,job+'/'+entry['relative_path'],manifest,entry,deadline,120);rows=read_json(manifest)['objects'];assert len(rows)==603 and [x['series_id'] for x in rows]==list(range(603))
    points=obs['recent_complete_points'];binding=points[-1]['descriptor']['binding'];receive=callback(config,source,binding,deadline)
    for bundle in points:
        if bundle['generation']>=21:receive({'progress':{'checkpoint_bundle':bundle,'rollout_objects':rows}},job,handle,rpc)
    while read_json(source/'ROLLOUT_ARCHIVE_PROGRESS.json')['verified_BO3']<603:receive({'progress':{'checkpoint_bundle':points[-1],'rollout_objects':rows}},job,handle,rpc)
    latest=read_json(source/'prediction-recovery/latest.json');assert latest['checkpoint_bundle']['generation']==23;full=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False);st=full['state'];old=torch.load(source/'prediction-recovery/000020/state.pt',map_location='cpu',weights_only=False)
    assert sha256(ROOT/latest['full_state']['path'])==points[-1]['descriptor']['checkpoint_sha256'];assert st['effective_unique']==124990 and st['optimizer_steps']==823 and st['version']==16 and st['cursor']==603 and len(st['pending'])==7331 and st['partial_PPO'] is None and st['rollouts_manifest']==rows
    assert semantic_digest(full['model'])==semantic_digest(old['model']) and semantic_digest(full['optimizer'])==semantic_digest(old['optimizer'])
    ids=[v for u in st['updates'] for v in u['first_epoch_successful_unique_identities']];assert len(ids)==len(set(ids))==124990 and len(st['updates'])==16 and all(u['input_complete_decisions']>=8192 for u in st['updates'][1:]);pending=[d['PF1_unique_identity'] for d in st['pending']];assert len(pending)==len(set(pending))==7331 and not set(ids).intersection(pending)
    candidate=copy.deepcopy(st);tail,last=recover_tail(ROOT,BASE/'train-S4',candidate,'S4');assert not tail and not last and semantic_digest(candidate)==semantic_digest(st)
    for generation in (22,23):
        folder=source/'prediction-recovery'/f'{generation:06}';local=read_json(folder/'LOCAL_FULL_ACK.json');server=read_json(folder/'SERVER_FULL_ACK.json');assert server['checkpoint_bundle']==local['checkpoint_bundle'] and server['local_ack_sha256']==sha256(folder/'LOCAL_FULL_ACK.json') and sha256(ROOT/local['full_state']['path'])==local['full_state']['sha256']
    code=render('''import pathlib,json,hashlib,base64
job=pathlib.Path(JOB);output=job/'control/research/autonomy/activations/PF1-prediction-input-20261118/train-S4';files=[]
for path in sorted(output.glob('*.json')):
 raw=path.read_bytes();assert len(raw)<8*1024*1024;files.append({'name':path.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()})
waits=[json.loads(path.read_bytes()) for path in (job/'HS2-wait-counters').glob('*.json')];print(json.dumps({'files':files,'waits':waits}))
''',JOB=job)
    payload=rpc(code,65,True);assert payload['waits'] and all(x['verified_shared_wait_seconds']==0 for x in payload['waits']);originals=SUPPORT/'original-output';originals.mkdir(exist_ok=True)
    for row in payload['files']:
        raw=base64.b64decode(row.pop('base64'));assert len(raw)==row['bytes'] and hashlib.sha256(raw).hexdigest()==row['sha256'];(originals/row['name']).write_bytes(raw);canonical=BASE/'train-S4'/row['name']
        if canonical.exists() and row['name'].startswith(('series-','parity-')):assert sha256(canonical)==row['sha256']
        elif not canonical.exists():canonical.write_bytes(raw)
    atomic_json(SUPPORT/'ORIGINAL_SMALL_FILE_BINDINGS.json',payload)
    start=datetime.fromisoformat(read_json(source/'config.json')['at']).timestamp();end=datetime.strptime(obs['identity']['ExecMainExitTimestamp'],'%a %Y-%m-%d %H:%M:%S UTC').replace(tzinfo=timezone.utc).timestamp();charge=math.ceil(end+1-start);assert 0<charge<=28800
    attempt={'attempt':1,'seconds':charge,'counted_execution_seconds':charge,'verified_shared_wait_seconds':0,'exit_code':None,'original_local_process_exit_code_unknown':True,'result':'failed','server_exit_code':int(obs['identity']['ExecMainStatus']),'all_original_failed_costs_retained':True,'reconstructed_after_local_controller_disappearance':True,'time_basis':'Original registration UTC through actual identity-bound systemd exit-second upper bound; conservative <2s rounding','terminal_evidence':ref(SUPPORT/'ACTUAL_TERMINAL_SOURCE_OBSERVATION.json')};atomic_json(source/'attempts.json',[attempt])
    result={'at':utcnow(),'accepted':True,'source_run_id':RID,'cause':'Original local finite/job/controller disappeared; original trigger UNCONFIRMED; exact server stopped after740s without complete local/server ACK','latest_original_complete_state':latest['full_state'],'generation':23,'effective_unique':124990,'optimizer_steps':823,'version':16,'complete_BO3_cursor':603,'pending_complete_decisions':7331,'partial_PPO':None,'all603_encoded_and_original_BO3_hashes_locally_verified':True,'all_first_epoch_unique_ids_audited':124990,'every_post_startup_input_ge8192':True,'original_latest_head_and_Adam_same_as_old20':True,'unACKed21_22_23_returned_at_actual_postterminal_time':True,'historical740s_failure_not_rewritten':True,'original_failed_GPU_seconds':charge,'verified_shared_wait_seconds':0,'source_runtime_unchanged':True,'no_parent_restart':True,'no_new_engineering_or_scientific_raw':True};atomic_json(SUPPORT/'RECOVERY_ACCEPTED.json',result)
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert s['active_run_id']==RID;prior=h['arms']['S4'];h['GPU_seconds_charged']+=charge;s['budget_used']['gpu_job_wall_hours']+=charge/3600;h['arms']['S4']={**prior,'last_run_id':RID,'raw_count':2,'complete':False,'effective_unique':124990,'optimizer_steps':823,'version':16,'BO3_cursor':603,'pending_complete_decisions':7331,'counted_GPU_seconds':prior['counted_GPU_seconds']+charge,'forecast_valid_GPU_seconds':prior['forecast_valid_GPU_seconds']+charge,'forecast_valid_unique':124990,'latest_complete_state':latest['full_state'],'recovery':ref(SUPPORT/'RECOVERY_ACCEPTED.json'),'unique_first_epoch_identities_audited':124990};h['last_training_run_id']=RID;h['finite_executor']=None;h['S4_controller_loss_recovery']=ref(SUPPORT/'RECOVERY_ACCEPTED.json');h['status']='S4_latest_complete_controller_recovery_accepted';elapsed=time.monotonic()-began;h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['support_costs'].append({'at':utcnow(),'kind':'same_original_S4_002_full_terminal_archive_reconciliation','seconds':elapsed,'new_raw':0,'new_science':0});s.update(active_run_id=None,active_job=None,current_phase='PF1_S4_LATEST_RECOVERY_READY',updated_at=utcnow());atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,current_phase=s['current_phase'],active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);assert read_json(lock)['run_id']==RID;lock.unlink();print(json.dumps(result))
if __name__=='__main__':main()
