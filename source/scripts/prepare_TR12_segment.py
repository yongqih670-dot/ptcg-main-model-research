"""Bind a single audited full-state continuation without changing frozen science."""
import argparse
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.volume_scope import AUTH,PARENT
from ptcg_lab.volume_extension import validate_local
from ptcg_lab.stage_control import validate_stage_job

def ref(path):
    path=Path(path);return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}

def main():
    started=time.perf_counter();p=argparse.ArgumentParser()
    p.add_argument('--audit',required=True);p.add_argument('--acceptance',action='store_true');a=p.parse_args()
    early_stop=(ROOT/'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json').exists()
    if early_stop and not a.acceptance:raise RuntimeError('User ended TR12 training; no new segment may be prepared')
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT,s)
    phase=s['forward_phases']['TR12'];auditdir=ROOT/'runs'/a.audit
    assert auditdir.resolve().parent==ROOT/'runs'
    m=read_json(auditdir/'metrics.json');auditcfg=read_json(auditdir/'config.json')
    sourceid=phase['training_run_ids'][-1] if phase['training_run_ids'] else PARENT
    assert m['complete'] and m['source_run_id']==sourceid
    source=ROOT/'runs'/sourceid;lease=read_json(source/'remote-job.json')
    base=read_json(ROOT/'configs/tr11-authorized-attempt2.json')
    keys=['project_path','project_id','host','port','user','identity_file','input_capsule',
        'audit_config_template','audit_config_template_sha256','protected_actor_source_manifest_path',
        'protected_actor_source_manifest_sha256','server_project_root','server_resource_profile',
        'HDD2_migration_acceptance','CPU_sampler_acceptance','ACK_lag_barrier_acceptance',
        'HDD2_production_archive_acceptance','matched_reference_path','matched_reference_sha256',
        'authorized_gpu_indices','gpu_selection_at_start']
    c={k:base[k] for k in keys}
    probe=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json')
    # Startup always repeats the actual per-card idle and foreign-process check.
    c.update(gpu_index=6,gpu_uuid=base['gpu_uuid'],gpu_preflight_evidence=ref(ROOT/probe['path']))
    identity=('TR12_PARENT_ACCEPTANCE' if sourceid==PARENT else 'TR12_RECOVERY_ACCEPTANCE_002') if a.acceptance else 'TR12'
    if early_stop and a.acceptance:identity='TR12_EARLY_STOP_GPU_ACCEPTANCE'
    c.update(job_kind='remote_train_ppo',check_variant='volume_extension',hypothesis_id=identity,
        budget_hypothesis_id='TR12',forward_phase='TR12',TR12_authorization=AUTH,workers=1,
        maximum_attempts=1,training_wall_seconds=1800 if a.acceptance else 28800,
        engineering_only=a.acceptance,model_selection_forbidden=True,parent_acceptance_only=a.acceptance,
        sampling_device='cpu',consumed_reference_barrier_required=True,
        actual_decision_accounting='unique_successful_first_epoch_coverage_v1',
        training_config_template='configs/training/tr12_volume_320768.json',
        training_config_template_sha256=sha256(ROOT/'configs/training/tr12_volume_320768.json'),
        storage_profile=auditcfg['storage_profile'],source_run_id=sourceid,source_point=m['source_point'],
        source_state_audit=ref(auditdir/'metrics.json'),numeric_reference=m['numeric_reference'],
        source_remote_evidence=m['source_remote_evidence'],source_league_sha256=m['source_league_sha256'],
        source_inflight=m['source_inflight'],reserved_future_bytes=2**30,
        existing_restore_source={'run_id':sourceid,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
            'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],
            'checkpoint_reference':m['source_point']['checkpoint'],'cursor':m['source_point']['cursor']},
        source_evidence={n:sha256(source/n) for n in ['metrics.json','remote-training-manifest.json','remote-job.json','remote-terminal.json']},
        primary_change='Only additional successful unique PPO volume; inherit every full current state and retain fixed TR11 science.',
        success_criteria='Zero-update full-state GPU and archive acceptance.' if a.acceptance else
            'Fixed absolute actual unique endpoint369941, followed by frozen5650BO3 protocol; no intermediate selection.')
    from ptcg_lab.phase_timing import SPEC
    c.update(phase_timing=SPEC,complete_postcheckpoint_tail=m.get('complete_postcheckpoint_tail'))
    if phase.get('active_clock_authorization'):
        from ptcg_lab.active_clock import SPEC as CLOCK_SPEC
        c['active_clock']=CLOCK_SPEC
    if a.acceptance:c.update(acceptance_identity=identity,no_training_updates=True)
    inventory=ROOT/m['archive_inventory']['path'];assert sha256(inventory)==m['archive_inventory']['sha256']
    c['local_archive_sources']=[]
    for row in read_json(inventory)['objects']:
        ackpath=ROOT/row['ack']['path'];assert sha256(ackpath)==row['ack']['sha256']
        ack=read_json(ackpath);assert ack['sha256']==row['object_sha256']
        c['local_archive_sources'].append({'storage':'gzip_ack','sha256':row['object_sha256'],
            'archive_root':row['archive_root'],'ack':ack})
    name=('parent-acceptance' if sourceid==PARENT else 'recovery-acceptance-002') if a.acceptance else f"segment-{len(phase['training_run_ids'])+1:03d}"
    if early_stop and a.acceptance:name='early-stop-gpu-acceptance'
    cp=ROOT/'configs/TR12'/f'{name}.json'
    if cp.exists():
        assert read_json(cp)==c,'Existing immutable segment config differs'
        print({'existing_config':cp.relative_to(ROOT).as_posix()});return
    validate_local(ROOT,c,time.time()+(1799 if a.acceptance else 28799))
    pr=ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
    if a.acceptance:
        assert not pr.exists()
        plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
            'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':1800,
            'allowed_job_kinds':['remote_train_ppo'],'config_hashes':[],'authority':AUTH}
    else:
        plan=read_json(pr)
        backup=ROOT/'research/autonomy/activations/TR12-volume-320768-20261028'/f'prereg-before-{name}.json'
        assert not backup.exists();backup.write_bytes(pr.read_bytes())
        plan['source_and_runtime_bindings_pending']=False
        plan.setdefault('segment_bindings',[]).append({'config':cp.relative_to(ROOT).as_posix(),
            'source':sourceid,'full_source_audit':c['source_state_audit'],'at':utcnow()})
    plan['config_hashes'].append(canonical_hash(c));atomic_json(pr,plan);atomic_json(cp,c)
    ledger=s['research_stage']['engineering_tasks' if a.acceptance else 'hypotheses']
    if a.acceptance:ledger[identity]={'status':'registered','diagnostic':False,'run_ids':[]}
    ledger[identity].update(preregistration_path=pr.relative_to(ROOT).as_posix(),preregistration_sha256=sha256(pr))
    validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,not a.acceptance,False)
    elapsed=time.perf_counter()-started;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_SEGMENT_BINDING',
        'budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'config':ref(cp)})
    s['updated_at']=utcnow();atomic_json(sp,s)
    print({'config':cp.relative_to(ROOT).as_posix(),'complete_source':sourceid,'archive_objects_reused':len(c['local_archive_sources'])})

if __name__=='__main__':main()
