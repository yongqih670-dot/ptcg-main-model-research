"""Focused stage/storage gates and isolated uploaded-source import smoke."""
from pathlib import Path
import base64,copy,hashlib,json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr16_scope import validate_stage,validate_shared,AUTH
from ptcg_lab.active_clock import validate_local as clock
from ptcg_lab.storage_profile import validate as storage_validate,ticket_ceiling
from ptcg_lab.server_trial import trial_source_files,input_objects
from ptcg_lab.tr16_framework import manifest_fields
from ptcg_lab.shared_server_safety import validate_shared_server_job
D=e.DEST

def main():
 s=e.idle_state();p=read_json(R/'research/autonomy/policy.json');phase=s['forward_phases']['TR16']
 cfg=e.make_training(0,read_json(R/phase['latest_full_state_audit']['path']))
 cfg.update(engineering_only=True,parent_acceptance_only=True,TR16_latest_acceptance=True,
  training_wall_seconds=3600,reserved_future_bytes=2*2**30,no_training_updates=True,inline_archive_postflight=False)
 path=e.register_config(cfg,'local-admission-only');cfg=read_json(path)
 validate_stage(R,cfg,p,s,False,False);validate_shared(R,cfg,s);validate_shared_server_job(R,cfg,s);clock(R,cfg,s)
 failures=[]
 def reject(label,fn):
  try:fn()
  except (ValueError,RuntimeError):failures.append(label)
  else:raise AssertionError('Gate failed: '+label)
 bad=copy.deepcopy(cfg);bad['TR16_authorization']={};reject('authority',lambda:validate_stage(R,bad,p,s,False,False))
 bad=copy.deepcopy(cfg);bad['gpu_index']=3;reject('GPU scope',lambda:validate_shared(R,bad,s))
 from ptcg_lab.tr16_prepare import validate_training
 train=read_json(R/'research/autonomy/TR16-training-frozen.json');prior=read_json(R/'research/autonomy/TR15-training-frozen.json')
 validate_training(train,prior);bad=copy.deepcopy(train);bad['ppo']['epochs']+=1
 reject('PPO change',lambda:validate_training(bad,prior))
 bad=copy.deepcopy(train);bad['target_decisions']+=1;reject('endpoint change',lambda:validate_training(bad,prior))
 profile=read_json(D/'SERVER_STORAGE_PROFILE.json');bad=copy.deepcopy(profile);bad['hard_max_bytes']+=1
 reject('storage ceiling',lambda:storage_validate(bad,Path(profile['root'])))
 old=read_json(R/'research/autonomy/preparations/TR16-volume-600000-20261102/SERVER_STORAGE_BEFORE.json')
 assert ticket_ceiling({'storage_profile':json.loads(old['.ptcg-storage.json']['text']),'project_root':profile['root']})==80*2**30
 files=trial_source_files(R,R,cfg)
 isolated=D/'isolated-source';isolated.mkdir(exist_ok=True)
 for name,data in files.items():
  target=isolated/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
 result=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-B','-c',
  'import ptcg_lab.tr16_train,ptcg_lab.tr16_source,ptcg_lab.tr16_cold_recovery,ptcg_lab.server_trial_worker,ptcg_lab.server_trial_agent;print("isolated imports passed")'],
  cwd=isolated,text=True,capture_output=True,timeout=60)
 if result.returncode:raise RuntimeError(result.stderr[-2500:])
 _,mapping,training,_=input_objects(R,R,cfg)
 manifest={'file_map':mapping,'training_config':training,'source_v2':cfg['source_v2'],
  'source_point':cfg['source_point'],'acceptance_reuse':cfg['acceptance_reuse'],
  'source_remote_evidence':cfg['source_remote_evidence'],'existing_restore_source':cfg['existing_restore_source'],
  **manifest_fields(R,cfg)}
 payload={n:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for n,data in files.items()}
 frame={'method':'initialize','params':{'files':payload,'manifest_base64':base64.b64encode(json.dumps(manifest).encode()).decode()}}
 size=len(json.dumps(frame).encode());assert size+20000<2**20,('RPC headroom',size)
 report={'at':utcnow(),'complete':True,'valid_engineering_scope_passed':True,'unchanged_PPO_parent_settings':True,
  'rejected_changes':failures,'old_ticket80GiB_preserved':True,'isolated_server_import_smoke':True,
  'uploaded_source_count':len(files),'estimated_initialize_frame_bytes':size,'reserved_additional_frame_headroom':20000,
  'latest_parent_state':407152,'scientific_updates_in_this_check':0}
 atomic_json(D/'LOCAL_DIFFERENCE_CHECKS.json',report);print(json.dumps(report))
if __name__=='__main__':main()
