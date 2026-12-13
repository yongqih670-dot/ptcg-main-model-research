"""Bind exact reversible retirement of one redundant project install cache."""
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.local_cache_retirement import windows_security,owned,CACHE,WHEEL
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current heavy job first')
validate_no_unreconciled_remote(root,state)
identity='LOCAL_REDUNDANT_INSTALL_CACHE_RETIREMENT'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing retirement, never duplicate a partial deletion')
sid,owner=windows_security();sandbox=root/'research/autonomy/engineering/local-sandbox-runs-owner-20261026.json';proof=read_json(sandbox)
if not proof['project_runs_container_owner_matches_current_Codex_sandbox']:raise ValueError('Trusted runs container owner evidence missing')
owned(root,root/CACHE,sid,owner,proof['owner_sid_sha256']);owned(root,root/WHEEL,sid,owner,proof['owner_sid_sha256'])
old=root/'runs/20261024T113758Z_hybrid-linux-wheelhouse_904030'
config={'job_kind':'local_cache_retirement','hypothesis_id':identity,'project_path':str(root),'workers':1,'maximum_attempts':1,
    'cache_relative':CACHE,'wheel_relative':WHEEL,'wheel_sha256':'d252cf975fb18c94a85336323ad425f473df56dab35a44b00399bd70c7a3b997',
    'source_attempts_sha256':sha256(old/'attempts.json'),'owner_sid_sha256':hashlib.sha256(sid.encode()).hexdigest(),
    'runs_container_owner_sid_sha256':proof['owner_sid_sha256'],
    'runs_container_evidence':{'path':sandbox.relative_to(root).as_posix(),'sha256':sha256(sandbox)},
    'primary_change':'Retire only1.514GiB/11842 redundant unzipped publicTorch installcache files, after wholepinnedwheel SHA and every fullmember SHA +OSowner+canonicalpath pass. No recursive deletion; retainoriginalwheel/fullmanifest/allscientificdata/oldattempts andlogs.',
    'success_criteria':'Everyremovedbyte recoverable exactly from retainednamedwheelmember; log all originalfullhashes/fileidentities and individualunlinks; no thirdtrainingattempt, fee credit or source/config/attempt/scientificdata modification.'}
cp=root/'configs/local-redundant-install-cache-retirement.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['local_cache_retirement'],'maximum_attempts':1,'requested_wall_seconds_max':900,
    'config_hashes':[canonical_hash(config)],'expected_cache_files':11842,'expected_cache_bytes':1625917636,
    'source_code_sha256':sha256(root/'ptcg_lab/local_cache_retirement.py'),
    'local_test_log_sha256':sha256(root/'research/autonomy/engineering/local-cache-retirement-tests-20261026.log'),
    'no_deletion_before_all_member_hashes_pass':True,'no_directory_deletion':True}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','run_ids':[],'diagnostic':False,
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='LOCAL_REDUNDANT_INSTALL_CACHE_RETIREMENT_REGISTERED',
    next_action='Run900s controlled localCPU retirement as project OSowner, first fullwheel/member verification then exactsingle-filecacheunlinks. Retain all scientificdata andoldbudget. After margin restored, actual localLinuxCPU remains required.')
atomic_json(sp,state)
print({'config':str(cp),'CPU_wall_max':900,'cache_files_max':11842,'bytes_max':1625917636,'all_verification_before_first_unlink':True})
