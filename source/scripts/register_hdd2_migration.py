"""Preregister one controlled lossless HDD2 copy under the existing stage."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.storage_profile import OLD,NEW


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Existing job must be reconciled')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    name='HDD2_LOSSLESS_COLD_MIGRATION'
    if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing migration allowance must be recovered, never reset')
    prior=read_json(root/'configs/tr09-fresh-server.json')
    config={k:prior[k] for k in ['host','port','user','identity_file','server_resource_profile']}
    config.update(job_kind='server_storage_migration',hypothesis_id=name,project_path=str(root),
        workers=1,maximum_attempts=1,engineering_only=True,no_training_updates=True,model_selection_forbidden=True,
        source_root=OLD,target_root=NEW,migration_authority=s['storage_migration']['authority'],
        io_bytes_per_second=16*2**20,
        primary_change='Cold copy all own server files to HDD2; retain hardlinks, symlink text, full source/destination SHA. No old scientific record changes.',
        success_criteria='<=7200s oneCPUjob with2CPU32GiB, kernel caps, target50GiB including old retained source and20GiB free. Full immutable copy and local manifest archive. No training or switch until separate actual acceptance.')
    cp=root/'configs/hdd2-cold-migration.json';atomic_json(cp,config)
    pp=root/f'research/autonomy/preregistrations/{name}.json'
    atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
        'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':7200,
        'allowed_job_kinds':['server_storage_migration'],'config_hashes':[canonical_hash(config)]})
    s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
    validate_stage_job(root,config,p,s,False,False);validate_shared_server_job(root,config,s)
    s['storage_migration'].update(copy_config=cp.relative_to(root).as_posix(),copy_registered_at=utcnow())
    atomic_json(sp,s);print({'config':str(cp),'registered':True,'server_training_started':False})


if __name__=='__main__':main()
