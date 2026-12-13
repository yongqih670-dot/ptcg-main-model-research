"""Bind the sole original TR08 continuation to its complete terminal evidence."""
import base64,copy,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import remote_source_files,input_objects
from ptcg_lab.resource_profile import bind_manifest


def main():
    p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
    if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
    validate_activation(p,policy,s);validate_no_unreconciled_remote(p,s)
    rid='20261026T085757Z_tr08-actor-lr3e6-CPU-sampling_868ff0';first=p/'runs'/rid;fl=read_json(first/'remote-job.json')
    h=s['research_stage']['hypotheses']['TR08'];old_path=p/h['preregistration_path'];old=read_json(old_path)
    if h.get('remaining_original_training_attempts')!=1 or len(h['run_ids'])!=1 or old['training_attempts_max']!=2 or old['training_wall_seconds_max']!=14400:
        raise ValueError('Only the one original remaining second attempt is authorized')
    def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
    audit_path=p/'runs/20261026T110518Z_tr08-cold-audit-schema-repair_8008b9/analysis.json';audit=read_json(audit_path)
    if not audit.get('complete') or audit['source_run_id']!=rid or audit['pending_decisions']!=6015 or audit['trained_decisions']!=16523:
        raise ValueError('Actual complete full cold recovery audit differs')
    archive=p/'runs'/audit['archive_run_id'];receipts=read_json(archive/'file-receipts.json')
    # Read-through the retired32 redundant tensors back to exact original bytes.
    from ptcg_lab.evidence_tiering import read_missing
    retired=0
    for row in receipts:
        path=archive/'archive'/row['path']
        if path.exists():continue
        data=read_missing(path)
        if data is None or len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:
            raise ValueError('Retired forensic copy lacks exact original byte readback')
        retired+=1
    if retired!=32:raise ValueError('Expected exact32-copy lossless readback')
    readback=p/'research/autonomy/engineering/TR08-first-tiering-actual-full-readback-20261026.json'
    if not readback.exists():atomic_json(readback,{'at':utcnow(),'complete':True,'original_full_raw_SHA_readback_files':retired,'original_bytes':320608724,'archive':ev(archive/'file-receipts.json'),'science_sources_unchanged':True})
    capacity_path=p/'research/autonomy/engineering/server-capacity-20261026T1109257001390000.json';capacity=read_json(capacity_path)['actual']
    plans=[]
    for name in ['20261025T212721Z_tr07-v01_2f8e6f','20261025T233324Z_tr07-CPU-sampler-startup-repair_bb99ae']:
        src=p/'runs'/name;lease=read_json(src/'remote-job.json');validate_no_unreconciled_remote(p,{'remote_job':lease})
        acks=[read_json(f) for f in (src/'online-archive').rglob('acks/*.json')];by_path={r['object']:r for r in acks}
        objects=[]
        for row in capacity['old_engineering_tensor_candidates']:
            prefix='jobs/'+name+'/'
            if not row['path'].startswith(prefix):continue
            relative=row['path'][len(prefix):]
            if not relative.startswith(('checkpoint-commits/objects/','league/','rollouts/')) or relative not in by_path:continue
            ack=by_path[relative];verify_archive(src/'online-archive',ack)
            if row['identity'][4]!=1005 or row['nlink']!=1 or row['bytes']!=ack['bytes']:raise ValueError('Terminal tensor OS metadata differs')
            objects.append({'path':relative,'bytes':ack['bytes'],'sha256':ack['sha256'],'file_identity':row['identity'][:4],'retained_local_ACK':ack})
        if not objects:raise ValueError('No exactly backed obsolete tensor plan')
        spec={'run_id':name,'manifest_sha256':sha256(src/'remote-training-manifest.json'),'identity':lease['identity'],'lease_epoch':lease['lease_epoch']}
        if lease.get('journal_terminal_proof'):spec['journal_terminal_proof']=lease['journal_terminal_proof']
        plans.append({'source':spec,'objects':objects,'durable_local_primary_archive':str(src/'online-archive')})
    released=sum(r['bytes'] for plan in plans for r in plan['objects'])
    if capacity['project_logical_bytes_all_regular_names']-released+768*2**20+4*2**20>10*2**30:
        raise ValueError('Cold retained-workspace forecast still exceeds quota')
    probe_ref=read_json(p/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(p/probe_ref['path']);gpu=probe.get('selected')
    if not gpu:raise RuntimeError('No authorized idle GPU; do not allocate a research run')
    c=copy.deepcopy(read_json(first/'config.json'))
    for key in ['terminal_cache_retirement','post_retirement_forecast_bytes','matched_reference_path','matched_reference_sha256']:c.pop(key,None)
    point=audit['source_point'];authority=s['server_resource_profile_authorization'];auth=read_json(p/authority['path'])
    proof={k:audit[k] for k in ['source_progress_sha256','source_index_sha256','source_payload_config_sha256']};proof['local_audit']=ev(audit_path)
    c.update(check_variant='derived_scientific',training_attempt_index=2,original_training_run_id=rid,prior_training_seconds=audit['first_attempt_seconds'],
        gpu_index=gpu['index'],gpu_uuid=gpu['uuid'],gpu_preflight_evidence=ev(p/probe_ref['path']),source_league_sha256=audit['source_league_sha256'],source_inflight=None,
        existing_restore_source={'run_id':rid,'manifest_sha256':audit['source_manifest_sha256'],'identity':fl['identity'],'lease_epoch':fl['lease_epoch'],
            'journal_terminal_proof':fl['journal_terminal_proof'],'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
        source_transport_recovery=proof,additional_complete_tail=audit['additional_complete_tail'],reserved_future_bytes=512*2**20,
        terminal_cache_retirement=plans,post_retirement_forecast_bytes=768*2**20,parent_terminal_evidence=ev(first/'remote-terminal.json'),
        server_resource_profile={'schema':'per_GPU_CPU_RAM_share_v1','authorization_sha256':authority['sha256'],
            'machine_evidence_sha256':auth['actual_machine_evidence']['sha256'],'observed_machine':{'logical_CPU':32,'GPU_count':8,'RAM_total_bytes':540673888256},
            'cpu_quota_cores':2,'memory_max_bytes':32*2**30})
    # Every required original byte is a local rawfile or a fully verified GZIP.
    primary={r['object']:r for r in [read_json(f) for f in (first/'online-archive').rglob('acks/*.json')]}
    local=[]
    for ref in [point['checkpoint'],point['prefix'],*point['pending'],*audit['additional_complete_tail']]:
        ack=primary.get(ref['path'])
        if ack and (ack['sha256'],ack['bytes'])==(ref['sha256'],ref['bytes']):
            verify_archive(first/'online-archive',ack);local.append({'storage':'gzip_ack','sha256':ack['sha256'],'archive_root':(first/'online-archive').relative_to(p).as_posix(),'ack':ack})
        else:
            path=archive/'archive'/ref['path']
            if path.stat().st_size!=ref['bytes'] or sha256(path)!=ref['sha256']:raise ValueError('Unmatched complete original raw object changed')
            local.append({'path':path.relative_to(p).as_posix(),'sha256':ref['sha256'],'bytes':ref['bytes']})
    c['local_archive_sources']=local
    # Conservative pre-reservation frame estimate includes the full manifest.
    _,mapping,training,_=input_objects(p,p,c)
    manifest={'schema_version':1,'mode':'derived_scientific','files':[],'file_map':mapping,'training_config':training,
        'input_capsule':c['input_capsule'],'existing_restore_source':c['existing_restore_source'],'source_league_sha256':c['source_league_sha256'],
        'source_inflight':None,'source_postcommit_recovery':None,'online_archive_enabled':True,'archive_storage_codec':'gzip',
        'cooperative_resource_control':True,'reserved_future_bytes':c['reserved_future_bytes'],'engineering_only':False,
        'source_transport_recovery':proof,'additional_complete_tail':c['additional_complete_tail'],'terminal_cache_retirement':plans,
        'post_retirement_forecast_bytes':c['post_retirement_forecast_bytes'],'sampling_device':'cpu','CPU_sampler_acceptance_sha256':c['CPU_sampler_acceptance']['sha256']}
    manifest=bind_manifest(p,c,manifest);files=remote_source_files(p)
    files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
    payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
    raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
    frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
    if frame>=1024**2:raise ValueError('Initialize frame exceeds1MiB before raw reservation')
    review={'at':utcnow(),'hypothesis_id':'TR08','sources':{f.relative_to(p).as_posix():sha256(f) for f in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
        'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],'actual_first_training_stop_evidence':ev(audit_path),
        'CPU_runtime_activation':ev(p/'research/autonomy/activations/TR07-CPU-sampling-20261026/receipt.json'),
        'actual_GPU_CPU_parity_and_fresh_restore_required_before_optimizer':True,'actual_CPU_rollout_GPU_parity_required_before_each_optimizer':True,
        'source_payload_frame_bytes_upper_bound':frame,'terminal_cache_retirement_logical_bytes':released,'capacity_evidence':ev(capacity_path),
        'lossless_readback':ev(readback),'original_second_attempt_only':True,'no_fresh_initializer_or_new_hypothesis':True}
    review['sources']['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py')
    review_path=p/'research/autonomy/engineering/TR08-original-second-training-route-20261026.json';atomic_json(review_path,review)
    s['shared_server_safety']['derived_training_entrypoint_review']=ev(review_path)
    cp=p/'configs/tr08-original-second-server.json';atomic_json(cp,c)
    plan=copy.deepcopy(old);plan['config_hashes'].append(canonical_hash(c));plan['derived_continuation_binding']={'at':utcnow(),'previous_preregistration':ev(old_path),
        'actual_full_recovery_audit':ev(audit_path),'full_source_point':point,'all_37_complete_BO3_inherited':True,'first_cost_preserved':audit['first_attempt_seconds'],
        'new_future_resource_authorization':authority,'remaining_original_attempts':1,'no_scope_extension':True}
    pr=p/'research/autonomy/preregistrations/TR08-second-attempt.json';atomic_json(pr,plan)
    h.update(preregistration_path=pr.relative_to(p).as_posix(),preregistration_sha256=sha256(pr))
    s['research_stage']['engineering_tasks']['TR08_FIRST_LOSSLESS_FORENSIC_REPLICA_TIERING'].update(status='completed',result_evidence=ev(p/'runs/20261026T110857Z_tr08-first-lossless-replica-tiering_86c27e/metrics.json'))
    validate_stage_job(p,c,policy,s,True,False);validate_shared_server_job(p,c,s)
    s.update(updated_at=utcnow(),current_phase='TR08_ORIGINAL_SECOND_ATTEMPT_REGISTERED',
        next_action='Run one originalsecond<=7200s from full16523committed+6015pending; actual kernel2CPU/32GiB, strict48CPU/GPU logp/value and sameGPUfresh RNG/output before optimizer. Eachbatch parity staysmandatory. No third or renaming; fixed scientific32768target and final reserves.')
    atomic_json(sp,s);print({'config':str(cp),'frame_bytes':frame,'old_tensor_cache_bytes':released,'source_trained':16523,'source_pending':6015,'attempt':2})


if __name__=='__main__':main()
