import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current copy first')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    row=s['research_stage']['engineering_tasks']['HDD2_LOSSLESS_COLD_MIGRATION']
    if len(row['run_ids'])!=1:raise ValueError('One actual controlled copy required')
    cr=root/'runs'/row['run_ids'][0];m=read_json(cr/'metrics.json')
    if not m.get('complete') or not m.get('progress',{}).get('source_unchanged'):raise ValueError('Full source/destination verification required')
    digest=sha256(cr/'full-copy-manifest.json.gz')
    if digest!=m['progress']['manifest_sha256']:raise ValueError('Full migration manifest not durably archived')
    name='HDD2_ACTUAL_FULL_RECOVERY_ACCEPTANCE'
    if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing acceptance must be recovered')
    c=read_json(root/'configs/hdd2-cold-migration.json')
    c.update(job_kind='server_storage_acceptance',hypothesis_id=name,copy_run_id=cr.name,copy_manifest_sha256=digest,
        primary_change='Actual relocated venv/officialcg BO3/twofull127model97optimizer/globalandCPU-RNG/CPU-GPU parity/blind/conditional/diskcap/identity andcontrolledstop acceptance;0PPO.',
        success_criteria='<=1800s singleidleauthorizedGPU2CPU32GiB; restore BOTH original TR09points plus newprocess, allpending/history andno sourcechange; stop exact owninvocation; full evidence local; no strengthclaim.')
    cp=root/'configs/hdd2-full-recovery-acceptance.json';atomic_json(cp,c)
    pp=root/f'research/autonomy/preregistrations/{name}.json'
    atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
        'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':1800,
        'allowed_job_kinds':['server_storage_acceptance'],'config_hashes':[canonical_hash(c)]})
    s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
    row.update(status='completed',completed_at=utcnow(),evidence_sha256={'metrics':sha256(cr/'metrics.json'),'manifest':digest})
    s['storage_migration'].update(copy_run_id=cr.name,copy_fully_verified=True,copy_manifest_sha256=digest,
        acceptance_config=cp.relative_to(root).as_posix())
    validate_stage_job(root,c,p,s,False,False);validate_shared_server_job(root,c,s)
    atomic_json(sp,s);print({'config':str(cp),'copy_complete':True,'switch_performed':False})


if __name__=='__main__':main()
