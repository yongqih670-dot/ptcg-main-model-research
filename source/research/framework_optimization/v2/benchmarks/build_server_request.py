"""Bind a concrete next CPU admission request; does not activate or connect."""
from pathlib import Path
import base64,hashlib,io,json,sys,time
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import read,full_hash,atomic_json

def main():
    import torch,psutil
    psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-3:]);torch.set_num_threads(1)
    from ptcg_lab.archive_compressed import verify_archive
    refinement=read(V2/'reports/FIXTURE_REFINEMENT.json')
    # Use the already accepted complete 104-decision tail handoff, not the
    # pre-tail v11 raw object. This is zero-step recovery, not model selection.
    source='20261028T110225Z_tr12-full-tail-GPU-acceptance_f85b47';directory=ROOT/'runs'/source
    index_path=directory/'remote-results/checkpoint-commits/index.json';point=read(index_path)['commits'][-1];cp=point['checkpoint']
    archive_root=directory/'online-archive';acks=[read(p) for p in (archive_root/source/'acks').glob('*.json')]
    ack=next(a for a in acks if a['object']==cp['path'] and a['sha256']==cp['sha256'])
    parent=torch.load(io.BytesIO(verify_archive(archive_root,ack,collect=True)),map_location='cpu',weights_only=False)
    lease=read(directory/'remote-job.json');terminal=directory/'remote-terminal.json'
    base=read(ROOT/'configs/post-tr05-journal-io-check.json')
    connection={k:base[k] for k in ('project_path','project_id','host','port','user','identity_file')}
    latest=read(ROOT/'runs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/config.json')
    config={**connection,**{k:latest[k] for k in ('server_project_root','storage_profile','server_resource_profile')},
        'job_kind':'remote_training_check','check_variant':'journal_io','workers':1,'check_wall_seconds':900,
        'engineering_only':True,'model_selection_forbidden':True,'no_training_updates':True,
        'administrative_limits_mode':'record_and_alert_only',
        'parent_terminal_evidence':{'path':str(terminal.relative_to(ROOT)).replace('\\','/'),'sha256':full_hash(terminal)[0]}}
    cursor={k:parent[k] for k in ('version','trained_decisions','next_series_id')}
    if cursor!=point['cursor'] or len(parent['archive_state']['live_expected'])!=1:raise ValueError('Accepted complete-tail parent differs')
    config['existing_restore_source']=dict(run_id=source,manifest_sha256=full_hash(directory/'remote-training-manifest.json')[0],
        identity=lease['identity'],lease_epoch=lease['lease_epoch'],checkpoint_reference=cp,cursor=cursor)
    refs=[];missing=[]
    cold1=ROOT/'runs/20261028T093904Z_tr12-full-state-tail_e16975/recovery-source/20261028T060043Z_tr12-volume-segment-001_a709d8'
    cold2=ROOT/'runs/20261029T033029Z_tr12-early-stop-cold-recovery-repair2_93c518/recovery-source/20261028T120947Z_tr12-volume-segment-002-timed_f86562'
    def reference(name,digest,local=None):
        paths=[p for p in [local,cold1/name,cold2/name] if p is not None and p.exists()]
        for p in paths:
            observed,size=full_hash(p)
            if observed==digest:
                row=dict(canonical_path=name,source_path=f'jobs/{source}/{name}',sha256=digest,bytes=size,
                         local_proof_path=str(p.relative_to(ROOT)).replace('\\','/'))
                refs.append(row);return row
        for a in acks:
            if a['object']==name and a['sha256']==digest:
                verify_archive(archive_root,a)
                row=dict(canonical_path=name,source_path=f'jobs/{source}/{name}',sha256=digest,bytes=a['bytes'],
                         local_archive_proof=dict(root=str(archive_root.relative_to(ROOT)).replace('\\','/'),ack=a))
                refs.append(row);return row
        missing.append(dict(canonical_path=name,sha256=digest));return None
    prefix_name=f"checkpoint-commits/objects/prefix-{parent['archive_origin_prefix_sha256']}.json"
    origin=reference(prefix_name,parent['archive_origin_prefix_sha256'])
    reference('league.json',refinement['league_sha256'],ROOT/refinement['league_path'])
    league=read(ROOT/refinement['league_path'])
    for item in league['snapshots']:reference(item['path'],item['sha256'])
    for item in parent['archive_state']['live_expected']:
        reference(item['trajectory_path'],item['trajectory_sha256'])
        reference(f"series/{item['series_id']:06d}.json",item['summary_sha256'])
    if missing:
        atomic_json(V2/'reports/SERVER_INPUTS_MISSING.json',dict(missing=missing,scope='local read-only proof; do not invent byte lengths'))
        raise ValueError('Some original server inputs need explicit existing-archive resolution')
    by_name={r['canonical_path']:r for r in refs};pending_decisions=0
    for row in parent['archive_state']['live_expected']:
        item=by_name[f"series/{row['series_id']:06d}.json"]
        if item.get('local_proof_path'):summary=read(ROOT/item['local_proof_path'])
        else:
            proof=item['local_archive_proof'];summary=json.loads(verify_archive(ROOT/proof['root'],proof['ack'],collect=True))
        if summary['statuses']!=['DONE','DONE']:raise ValueError('Incomplete pending BO3 in accepted source')
        pending_decisions+=summary['learner_decisions']
    if pending_decisions!=104:raise ValueError('Frozen complete-tail input differs from original accepted 104 decisions')
    candidate=V2/'reports/CANDIDATE_MANIFEST.json'
    spec=dict(engineering_only=True,kind='checkpoint_difference',write_read_MiB_per_second=4,
        full_parent_path=f'jobs/{source}/{cp["path"]}',full_parent_sha256=cp['sha256'],full_parent_bytes=cp['bytes'],parent_cursor=cursor,
        required_references=refs,origin_prefix_reference=origin,external_writer_reservation_bytes=64*2**20,
        forecast_growth_bytes=2*sum(r['bytes'] for r in refs)+cp['bytes']+386*2**20,
        candidate_manifest_path='research/framework_optimization/v2/reports/CANDIDATE_MANIFEST.json',
        candidate_manifest_sha256=full_hash(candidate)[0] if candidate.exists() else 'UNBOUND_UNTIL_FINAL_SOURCE_MANIFEST')
    config['framework_v2_acceptance']=spec
    path=V2/'reports/server-job-config.draft.json';atomic_json(path,config)
    request=dict(status='not_a_ticket_not_registered_not_started',created_at=time.time(),
        fixed_first_payload='CPU checkpoint_difference; zero optimizer/scientific updates; three commits and fresh field verification',
        candidate_config_path=str(path.relative_to(ROOT)).replace('\\','/'),candidate_config_sha256=full_hash(path)[0],
        source_recovery_index=dict(path=str(index_path.relative_to(ROOT)).replace('\\','/'),sha256=full_hash(index_path)[0]),
        parent_pending_complete_BO3=len(parent['archive_state']['live_expected']),parent_pending_decisions=pending_decisions,
        parent_checkpoint=cp,full_parent_cursor=cursor,reference_count=len(refs),staged_original_reference_bytes=sum(r['bytes'] for r in refs),
        proposed_forecast_growth_bytes=spec['forecast_growth_bytes'],first_payload_cpu_cores_max=3,memory_GiB_max=32,
        actual_share_recheck_required=True,server_paths_require_live_identity_ownership_mount_capacity_and_presence_probe=True,
        writable_root='/srv/storage2/project_user/ptcg-hybrid-v3',HDD1_retained_read_only_and_counted=True,
        registration_required_by_controller='00000000-0000-0000-0000-eae5e339ca7f',
        required_state_entry='engineering_scopes.framework_efficiency_v2 (active,receipt_path,receipt_sha256)',
        receipt_fields=['engineering_only=true','TR12_resume=false','new_scientific_training=false','candidate_manifest_sha256','workload_sha256','actual_environment_evidence'],
        workload_sha256=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        invocation='& .venv/Scripts/python.exe -B scripts/run_experiment.py --config research/framework_optimization/v2/reports/server-job-config.draft.json --label framework-v2-checkpoint-difference --wall-seconds 900',
        payload_command='python -B -m ptcg_lab.framework_v2_checkpoint --ticket <outer-runner-created ticket>',
        full_native_end_to_end_measured=False,GPU_AMP_native_parallel_acceptance_pending=True)
    atomic_json(V2/'reports/SERVER_ADMISSION_REQUEST.json',request)
    print(json.dumps({k:request[k] for k in ('status','reference_count','staged_original_reference_bytes','proposed_forecast_growth_bytes','parent_checkpoint')}))
if __name__=='__main__':main()
