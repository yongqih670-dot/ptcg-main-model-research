"""Install the prepared rule delta only between reconciled controlled jobs."""
from pathlib import Path
import hashlib,json,shutil,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
B=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/public-prize-difference-20261109'

def install():
 state=read_json(R/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Rule install requires a fully reconciled job boundary')
 validate_no_unreconciled_remote(R,state)
 phase=state['forward_phases']['NT1']
 if not phase.get('engineering_baseline_acceptance_complete') or phase.get('scientific_training_admitted'):
  raise ValueError('Seal the original engineering baseline with science held before installing the forward candidate')
 receipt=B/'INSTALLATION.json'
 if receipt.exists():
  value=read_json(receipt)
  for name,row in value['files'].items():
   if sha256(R/name)!=row['after_sha256']:raise ValueError('Installed rule delta source changed')
  return value
 if sha256(R/'ptcg_lab/nt1_tactics.py')!=sha256(B/'before-nt1_tactics.py'):raise ValueError('Original rule bytes changed before forward install')
 paths=['ptcg_lab/nt1_tactics.py','ptcg_lab/nt1_gpu_checks.py','ptcg_lab/nt1_server.py','ptcg_lab/nt1_prepare.py','ptcg_lab/nt1_cadence_acceptance.py','ptcg_lab/nt1_damage_audit.py']
 before={name:(R/name).read_bytes() for name in paths}
 backup=B/'before-installation'
 for name,data in before.items():
  dest=backup/name;dest.parent.mkdir(parents=True,exist_ok=True)
  if dest.exists() and dest.read_bytes()!=data:raise ValueError('Original installation backup differs')
  if not dest.exists():dest.write_bytes(data)
 def patch(name,old,new):
  path=R/name;value=path.read_text(encoding='utf-8')
  if value.count(old)!=1:raise ValueError('Expected exact single forward patch target: '+name)
  path.write_text(value.replace(old,new),encoding='utf-8')
 shutil.copyfile(B/'candidate/nt1_tactics.py',R/'ptcg_lab/nt1_tactics.py')
 helper=R/'ptcg_lab/nt1_public_effect_checks.py'
 if helper.exists():raise ValueError('Forward GPU mask helper already exists without installation receipt')
 shutil.copyfile(B/'candidate_gpu_mask_checks.py',helper)
 patch('ptcg_lab/nt1_gpu_checks.py',
  " output=Path(output);original={'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state())}",
  " if config.get('NT1_public_rule_GPU_mask_replay'):\n  from .nt1_public_effect_checks import gpu_mask_replay\n  gpu_mask_replay(model,decisions,features,output,partial)\n output=Path(output);original={'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state())}")
 patch('ptcg_lab/nt1_server.py',
  "'NT1_engineering_case':config.get('NT1_engineering_case'),",
  "'NT1_engineering_case':config.get('NT1_engineering_case'),\n            'NT1_public_rule_GPU_mask_replay':bool(config.get('NT1_public_rule_GPU_mask_replay')),")
 patch('ptcg_lab/nt1_server.py',
  "'NT1-next-step-reference.json','NT1-cold-next-step-comparison.json']:",
  "'NT1-next-step-reference.json','NT1-cold-next-step-comparison.json','NT1-public-rule-GPU-mask-replay.json']:")
 patch('ptcg_lab/nt1_prepare.py',
  "NT1_native_acceptance=manifest['engineering_only'],NT1_engineering_case=manifest.get('NT1_engineering_case'),",
  "NT1_native_acceptance=manifest['engineering_only'],NT1_engineering_case=manifest.get('NT1_engineering_case'),\n        NT1_public_rule_GPU_mask_replay=bool(manifest.get('NT1_public_rule_GPU_mask_replay')),")
 patch('ptcg_lab/nt1_damage_audit.py',
  "'predicted_prizes':round(result['prizes_3']*3),'attack_log_seen':False}",
  "'prize_known':bool(result['prize_known']),'predicted_prizes':round(result['prizes_3']*3) if result['prize_known'] else None,'attack_log_seen':False}")
 patch('ptcg_lab/nt1_cadence_acceptance.py',
  " with (output/'CPU-regression.log').open('wb') as stream:",
  " if config.get('NT1_public_rule_CPU_difference'):\n  modules=['test_nt1_tactics','test_nt1_damage_audit','test_nt1_evaluation_contract']\n with (output/'CPU-regression.log').open('wb') as stream:")
 patch('ptcg_lab/nt1_cadence_acceptance.py',
  " linux=None",
  """ rule_difference=None
 if config.get('NT1_public_rule_CPU_difference'):
  proof=config['NT1_public_rule_CPU_difference'];test=root/proof['test_script']['path']
  if sha256(test)!=proof['test_script']['sha256'] or sha256(root/'ptcg_lab/nt1_tactics.py')!=proof['candidate_sha256']:
   raise ValueError('Registered rule delta test/source changed')
  with (output/'public-rule-difference.log').open('wb') as stream:
   check=subprocess.run([sys.executable,'-B','-X','utf8',str(test),'-v'],cwd=root,stdout=stream,stderr=subprocess.STDOUT,timeout=300)
  if check.returncode:raise ValueError('Actual public lingering-effect difference regression failed')
  rule_difference={'complete':True,'candidate_sha256':proof['candidate_sha256'],'test_script':proof['test_script'],
   'log_sha256':sha256(output/'public-rule-difference.log'),'D0_zero_and_unaffected_original_inputs_bit_exact':True,
   'unsupported_prize_damage_and_cost_masks_verified':True,'new_scientific_decisions':0}
 linux=None"""
 )
 patch('ptcg_lab/nt1_cadence_acceptance.py',
  " atomic_json(output/'NT1-CPU-RUNTIME-ACCEPTED.json',row);atomic_json(output/'metrics.json',row)",
  " row['public_rule_CPU_difference']=rule_difference\n atomic_json(output/'NT1-CPU-RUNTIME-ACCEPTED.json',row);atomic_json(output/'metrics.json',row)")
 changed={name:{'before_sha256':hashlib.sha256(data).hexdigest(),'after_sha256':sha256(R/name)} for name,data in before.items()}
 changed['ptcg_lab/nt1_public_effect_checks.py']={'before_sha256':None,'after_sha256':sha256(helper)}
 for name in changed:compile((R/name).read_bytes(),name,'exec')
 result={'at':utcnow(),'complete':True,'science_admitted':False,'files':changed,
  'original_baseline_acceptance':phase['engineering_baseline_acceptance'],
  'candidate_only_not_GPU_acceptance':True,'original_weights_Adam_architecture_PPO_precision_and_engine_unchanged':True,
  'next_required':'Registered CPU delivery/rules proof then actual D1 GPU/native positive-step/two-cold/next-step/full archive delta.'}
 atomic_json(receipt,result);return result

if __name__=='__main__':print(install())
