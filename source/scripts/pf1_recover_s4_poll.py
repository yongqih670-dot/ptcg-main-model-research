"""Seal original S4 state and repair only PF1 live-control reconnect cadence."""
from pathlib import Path
import base64,hashlib,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_training import semantic_digest
from pb2_remote_transport import bounded_rpc,render,download_archive
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118';SUPPORT=BASE/'S4-001-transport-recovery-20261119'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def main():
    began=time.monotonic();deadline=time.time()+1500;s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'] and not h['finite_executor'];source=ROOT/'runs/20261118T191055Z_pf1-train_S4_001_4ffe6f';obs=read_json(SUPPORT/'ACTUAL_TERMINAL_SOURCE_OBSERVATION.json');assert obs['empty_cgroup'] and obs['no_active_project_service'];config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True};job='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+source.name
    before=SUPPORT/'before';before.mkdir(exist_ok=True)
    for path in [ROOT/'research/autonomy/state.json',ROOT/'research/autonomy/latest-continuation.json',source/'attempts.json',source/'prediction-recovery/latest.json']:(before/(path.parent.name+'-'+path.name+'.bin')).write_bytes(path.read_bytes())
    def rpc(code,timeout=45,retry_safe=True):return bounded_rpc(config,code,SUPPORT,deadline,timeout,retry_safe)
    entry=obs['manifest'];manifest_path=SUPPORT/'ORIGINAL_TERMINAL_ROLLOUT_MANIFEST.json';download_archive(config,ROOT,SUPPORT,job+'/'+entry['relative_path'],manifest_path,entry,deadline,120);rows=read_json(manifest_path)['objects'];assert len(rows)==494 and [r['series_id'] for r in rows]==list(range(494))
    handle=read_json(source/'remote-job.json');verified_bytes=0
    for row in rows:
        encoded=ROOT/row['canonical_path'];assert encoded.stat().st_size==row['encoded_bytes'] and sha256(encoded)==row['encoded_sha256'];receipt=read_json(source/'rollout-archive'/f"{row['series_id']:06}"/'LOCAL_FULL_ACK.json');assert receipt['rollout_object']==row and receipt['handle']==handle and receipt['encoded_and_original_bytes_verified'];verified_bytes+=row['original_bytes']
    latest=read_json(source/'prediction-recovery/latest.json');assert latest['checkpoint_bundle']['generation']==107 and sha256(ROOT/latest['full_state']['path'])==latest['full_state']['sha256'];full=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False);st=full['state'];assert st['effective_unique']==108302 and st['optimizer_steps']==714 and st['version']==14 and st['cursor']==494 and not st['pending'] and st['partial_PPO'] is None and st['rollouts_manifest']==rows
    ids=[v for u in st['updates'] for v in u['first_epoch_successful_unique_identities']];assert len(ids)==len(set(ids))==108302 and len(st['updates'])==14 and all(u['input_complete_decisions']>=8192 for u in st['updates'][1:]);old=torch.load(source/'prediction-recovery/000106/state.pt',map_location='cpu',weights_only=False);assert old['state']['optimizer_steps']==659 and semantic_digest(old['model'])!=semantic_digest(full['model'])
    for generation in (106,107):
        folder=source/'prediction-recovery'/f'{generation:06}';local=read_json(folder/'LOCAL_FULL_ACK.json');server=read_json(folder/'SERVER_FULL_ACK.json');assert server['checkpoint_bundle']==local['checkpoint_bundle'] and server['local_ack_sha256']==sha256(folder/'LOCAL_FULL_ACK.json') and sha256(ROOT/local['full_state']['path'])==local['full_state']['sha256']
    packet=render('''import pathlib,json,hashlib,base64
job=pathlib.Path(JOB);output=job/'control/research/autonomy/activations/PF1-prediction-input-20261118/train-S4';values=[]
for path in sorted(output.glob('*.json')):
 raw=path.read_bytes();assert len(raw)<8*1024*1024;values.append({'name':path.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()})
print(json.dumps({'files':values}))
''',JOB=job)
    values=rpc(packet,65)['files'];originals=SUPPORT/'original-output';originals.mkdir(exist_ok=True)
    for row in values:
        raw=base64.b64decode(row.pop('base64'));assert len(raw)==row['bytes'] and hashlib.sha256(raw).hexdigest()==row['sha256'];path=originals/row['name'];assert not path.exists();path.write_bytes(raw);canonical=BASE/'train-S4'/row['name']
        if canonical.exists() and row['name'].startswith(('series-','parity-')):assert sha256(canonical)==row['sha256']
        elif not canonical.exists():canonical.write_bytes(raw)
    atomic_json(SUPPORT/'ORIGINAL_SMALL_FILE_BINDINGS.json',values)
    ack107=next(x for x in obs['last_actual_ACKs'] if x['generation']==107);exit_mono=int(obs['identity']['ExecMainExitTimestampMonotonic'])/1e6;late=ack107['server_committed_monotonic']-exit_mono;assert 0<late<15
    attempts=read_json(source/'attempts.json');assert attempts[0]['seconds']==26150.953000000038 and attempts[0]['verified_shared_wait_seconds']==0 and obs['wait_counters'][0]['verified_shared_wait_seconds']==0
    result={'at':utcnow(),'accepted':True,'source_run_id':source.name,'latest_original_complete_state':latest['full_state'],'generation':107,'effective_unique':108302,'optimizer_steps':714,'version':14,'complete_BO3_cursor':494,'pending_complete_decisions':0,'partial_PPO':None,'first_epoch_unique_identities_audited':108302,'all_post_startup_inputs_ge8192':True,'494_original_BO3_local_encoded_hashes_match_prior_full_original_ACKs':True,'original_BO3_bytes_proved_via_unchanged_lossless_encoding':verified_bytes,'new55_actual_positive_steps_659_to714_in_latest107':True,'original_ACK107_arrived_after_worker_exit_seconds':late,'original_failed_cost_retained_seconds':attempts[0]['seconds'],'additional_GPU_seconds':0,'old740s_failure_and_late_ACK_history_not_rewritten':True,'repair':'PF1 read-only reconnect backoff5/10/15 then<=15s, normal healthy poll remains15s; original900s retry deadline and740/800s protections unchanged','CPU_replayed_transient_recovery_seconds':146,'legacy_same_test_seconds':230,'model_PPO_native_features_precision_and_science_gates_unchanged':True,'no_new_engineering_or_scientific_raw':True,'no_parent_restart':True}
    atomic_json(SUPPORT/'RECOVERY_ACCEPTED.json',result);s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'] and 'S4' not in h['arms'];h['arms']['S4']={'last_run_id':source.name,'raw_count':1,'complete':False,'effective_unique':108302,'optimizer_steps':714,'version':14,'BO3_cursor':494,'pending_complete_decisions':0,'counted_GPU_seconds':attempts[0]['counted_execution_seconds'],'forecast_valid_GPU_seconds':attempts[0]['counted_execution_seconds'],'forecast_valid_unique':108302,'latest_complete_state':latest['full_state'],'recovery':ref(SUPPORT/'RECOVERY_ACCEPTED.json'),'unique_first_epoch_identities_audited':108302};h['source_hashes']=[{'path':r['path'],'sha256':sha256(ROOT/r['path'])} for r in h['source_hashes']]
    if not any(r['path']=='scripts/pb2_remote_transport.py' for r in h['source_hashes']):h['source_hashes'].append(ref(ROOT/'scripts/pb2_remote_transport.py'))
    h['S4_transport_recovery']=ref(SUPPORT/'RECOVERY_ACCEPTED.json');elapsed=time.monotonic()-began;h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['support_costs'].append({'at':utcnow(),'kind':'same_original_S4_001_terminal_and_poll_cadence_recovery','seconds':elapsed,'new_raw':0,'new_science':0});s.update(current_phase='PF1_S4_LATEST_RECOVERY_READY',updated_at=utcnow());atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,current_phase=s['current_phase'],active_run_id=None,active_job_identity=None,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);print(json.dumps(result))
if __name__=='__main__':main()
