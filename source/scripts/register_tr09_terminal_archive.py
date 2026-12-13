"""One measured full cold archive; preserves the failed original controller."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr09_recovery_analysis import FIRST


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect existing job first')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    name='TR09_FIRST_FULL_TERMINAL_ARCHIVE'
    if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing archive allowance must be reconciled')
    source=root/'runs'/FIRST;cfg=read_json(source/'config.json')
    observation=root/f'research/autonomy/engineering/terminal-archive-inventory-{FIRST}.json'
    measured=read_json(observation)['actual']
    config={k:cfg[k] for k in ['project_path','project_id','host','port','user','identity_file']}
    config.update(job_kind='server_artifact_archive',hypothesis_id=name,source_run_id=FIRST,workers=1,maximum_attempts=1,
        server_read_only=True,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
        source_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
        maximum_source_files=1024,source_inventory_evidence={'path':observation.relative_to(root).as_posix(),'sha256':sha256(observation)},
        lossless_wire_compression=True,required_hashes=measured['required_hashes'],
        primary_change='Read-only all871 actual original TR09 outputs, full rawSHA+lossless compressed transport. Preserve failed6278.281s firstattempt, v2/16679+4112tail andsoleoriginalsecond.',
        success_criteria='Full401997452bytes/871files exactcurrentinventory and originalpositiveexit0source identity; all durable localSHA. No training, cleanup, renamedattempt or successclaim.')
    cp=root/'configs/tr09-first-terminal-archive.json';atomic_json(cp,config)
    pp=root/f'research/autonomy/preregistrations/{name}.json'
    atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
        'maximum_attempts':1,'requested_wall_seconds_max':900,'allowed_job_kinds':['server_artifact_archive'],'config_hashes':[canonical_hash(config)]})
    s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
    validate_stage_job(root,config,p,s,False,False);validate_shared_server_job(root,config,s);atomic_json(sp,s)
    print({'config':str(cp),'full_cold_original_files':measured['file_count'],'server_writes':False})


if __name__=='__main__':main()
