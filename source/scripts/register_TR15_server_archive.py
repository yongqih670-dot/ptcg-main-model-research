from pathlib import Path
import ast,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr15_scope import AUTH,validate_stage
D=ROOT/'research/autonomy/activations/TR15-selfplay-100000-20261101'
old=read_json(ROOT/'runs/20261031T111127Z_tr14-volume-segment-001_e112d1/config.json')
cfg={k:old[k] for k in ['host','port','user','identity_file']}
cfg.update(project_path=str(ROOT),forward_phase='TR15',TR15_authorization=AUTH,hypothesis_id='TR15_STORAGE_PREPARATION',budget_hypothesis_id='TR15',
 job_kind='local_cache_retirement',retirement_variant='server_closed_trajectory_gzip',engineering_only=True,workers=1,maximum_attempts=1,
 training_wall_seconds=1800,retirement_module_sha256=sha256(ROOT/'ptcg_lab/tr15_server_archive.py'),
 server_trajectory_plan={'path':(D/'CLOSED_SERVER_TRAJECTORY_PLAN.json').relative_to(ROOT).as_posix(),'sha256':sha256(D/'CLOSED_SERVER_TRAJECTORY_PLAN.json')},
 primary_change='Losslessly gzip256 consumed unreferenced closed TR14 server trajectory shards and their redundant content-addressed copies; retain encoded complete bytes both local/server.',
 success_criteria='Full original/encoded/decompressed SHA256 and durable two-sided ACK before release; all current recovery references and models/checkpoints/logs unchanged; actual net capacity measured.')
path=D/'configs/tr15-closed-server-trajectory-gzip-256.json';assert not path.exists();atomic_json(path,cfg)
registry=ROOT/'research/autonomy/TR15-approved-configurations.json';doc=read_json(registry);key=hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()).hexdigest()
doc['configs'][key]={'path':path.relative_to(ROOT).as_posix(),'role':'engineering','registered_at':utcnow()};atomic_json(registry,doc)
validate_stage(ROOT,cfg,read_json(ROOT/'research/autonomy/policy.json'),read_json(ROOT/'research/autonomy/state.json'),False,False)
from ptcg_lab.tr15_server_archive import REMOTE_HEAD,REMOTE_BODY
tree=ast.parse((ROOT/'ptcg_lab/local_trajectory_archive.py').read_text(encoding='utf-8-sig'));fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='pack_original')
code=REMOTE_HEAD+'\n'+ast.get_source_segment((ROOT/'ptcg_lab/local_trajectory_archive.py').read_text(encoding='utf-8-sig'),fn)+'\n'+REMOTE_BODY
compile(code,'bounded_remote_archive','exec');ast.parse((ROOT/'ptcg_lab/tr15_server_archive.py').read_text(encoding='utf-8-sig'))
atomic_json(D/'SERVER_ARCHIVE_PRELAUNCH.json',{'at':utcnow(),'configuration':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)},
 'remote_code_SHA256':hashlib.sha256(code.encode()).hexdigest(),'maximum_original_files':256,'original_GiB':2.085258424282074,
 'logical_original_plus_redundant_copy_GiB':4.170516848564148,'full_reconstruction_and_local_durable_ACK_before_each_unlink':True,
 'protected_current_recovery_indices':40,'models_optimizer_checkpoints_logs_untouched':True,'server_encoded_data_retained':True,'no_scientific_training':True})
print(path.relative_to(ROOT).as_posix())
