"""Freeze reviewed prospective source and latest-parent bindings."""
from pathlib import Path
import ast,copy,hashlib,io,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope,format_signature,canonical_hash
from ptcg_lab.tr16_scope import AUTH
from ptcg_lab.server_trial import trial_source_files
import torch
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
P=R/'research/autonomy/preparations/TR16-volume-600000-20261102'

def ref(p):return {'path':Path(p).relative_to(R).as_posix(),'sha256':sha256(p)}

def main():
 s=read_json(R/'research/autonomy/state.json');old=s['forward_phases']['TR15'];assert old['status']=='complete'
 cfg=read_json(R/old['remote_configuration_template']['path'])
 cfg.update(forward_phase='TR16',check_variant='tr16_native',hypothesis_id='TR16',budget_hypothesis_id='TR16',
  TR16_authorization=AUTH,training_config_template='research/autonomy/TR16-training-frozen.json',
  training_config_template_sha256=sha256(R/'research/autonomy/TR16-training-frozen.json'),
  engineering_only=True,parent_acceptance_only=True,TR16_latest_acceptance=True,TR16_native_acceptance=False,
  training_wall_seconds=3600,reserved_future_bytes=2*2**30,source_run_id=old['latest_full_state_source'])
 for key in list(cfg):
  if key.startswith('TR15_') or key in ('acceptance_reuse','GPU_cursor_difference_required'):cfg.pop(key)
 # Forward storage receipt is created by the separate bounded activation.
 value=copy.deepcopy(read_json(P/'SERVER_STORAGE_PROFILE.prepared.json'))
 value['authority'].update(scope='TR16 directly confirmed prospective storage capacity',direct_authority=AUTH)
 value.pop('preparation_only_not_installed',None)
 digest=canonical_hash(value['authority']);previous=value['authority_canonical_sha256'];value['authority_canonical_sha256']=digest
 code=(P/'storage_profile.prepared.py').read_text(encoding='utf-8-sig').replace(previous,digest)
 (R/'ptcg_lab/storage_profile.py').write_text(code,encoding='utf-8')
 atomic_json(D/'SERVER_STORAGE_PROFILE.json',value)
 basis=read_json(R/old['acceptance_reuse']['reference']['path'])
 assert basis['complete']
 # Exact accepted driver AST translated solely by stage/module IDs and numeric
 # lineage/endpoint constants; selfplay implementation is reused unchanged.
 original=(R/'ptcg_lab/tr15_train.py').read_text(encoding='utf-8-sig')
 expected=original.replace('TR15','TR16').replace('tr15','tr16').replace('307037','407152').replace('407037','1007152').replace('100000','600000').replace('from .tr16_selfplay','from .tr15_selfplay')
 actual=(R/'ptcg_lab/tr16_train.py').read_text(encoding='utf-8-sig')
 assert ast.dump(ast.parse(expected))==ast.dump(ast.parse(actual))
 scientific=scientific_sources(R)
 unchanged={k:v for k,v in basis['scientific_sources'].items() if k not in ('ptcg_lab/tr15_train.py','ptcg_lab/tr15_framework.py','ptcg_lab/archive_outbox.py')}
 for name,digest0 in unchanged.items():assert sha256(R/name)==digest0,name
 proof=read_json(R/old['latest_full_state_audit']['path']);cat=read_json(R/old['latest_archive_catalog']['path'])
 lookup={x['sha256']:x for x in cat['objects']}
 def load(ref0):
  row=lookup[ref0['sha256']];raw=verify_archive(R/row['archive_root'],row['ack'],collect=True)
  return torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)
 point=proof['latest_point'];latest={**load(point['model']['object']),**load(point['tail'])}
 assert latest['version']==54 and len(latest['updates'])==54 and latest['unique_PPO_trained_decisions']==407152
 assert canonical_hash(format_signature(latest))==basis['model_format_sha256']
 baseline=semantic_digest(latest['updates'])
 files=trial_source_files(R,R,cfg)
 # Bind precisely the uploaded server package, including all differences.
 server_sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
 original_native=read_json(R/'research/autonomy/activations/TR15-selfplay-100000-20261101/framework-v3-native-manifest.json')
 native=copy.deepcopy(original_native)
 native.update(at=utcnow(),authority=AUTH,runtime_sources=server_sources,
  basis_native_manifest_sha256=sha256(R/'research/autonomy/activations/TR15-selfplay-100000-20261101/framework-v3-native-manifest.json'),
  forward_difference='Stage dispatch/authority/endpoint and storage capacity only; identical PPO statements and frozen-self opponent.')
 atomic_json(D/'framework-v3-native-manifest.json',native)
 certificate=copy.deepcopy(basis)
 certificate.update(at=utcnow(),authority=AUTH,scientific_sources=scientific,
  phase_runtime_sources=server_sources,collector_runtime_sources={k:sha256(R/k) for k in basis.get('collector_runtime_sources',{})},
  training_config=read_json(R/'research/autonomy/TR16-training-frozen.json'),basis_TR15_certificate=old['acceptance_reuse']['reference'],
  driver_translation={'no_PPO_statement_change':True,'basis_driver_sha256':sha256(R/'ptcg_lab/tr15_train.py'),
   'TR16_driver_sha256':sha256(R/'ptcg_lab/tr16_train.py'),'only_stage_identity_module_bindings_parent_and_endpoint_constants':True},
  latest_parent_unique=407152,latest_parent_version=54)
 atomic_json(D/'ACCEPTANCE_REUSE.json',certificate)
 reuse=envelope(certificate,ref(D/'ACCEPTANCE_REUSE.json'))
 cfg.update(framework_v3_manifest=ref(D/'framework-v3-native-manifest.json'),acceptance_reuse=reuse,
  framework_v3_native_acceptance=old['framework_v3_native_acceptance'],require_exact_restored_GPU_state=True,
  evaluation_protocol=ref(R/'research/autonomy/TR16_EVALUATION_FROZEN.json'))
 atomic_json(D/'native-template.json',cfg)
 atomic_json(D/'FROZEN_BINDINGS.json',{'at':utcnow(),'authority':AUTH,'source_count':len(files),
  'source_bytes':sum(map(len,files.values())),'source_base64_estimate':sum((len(v)+2)//3*4+len(k)+110 for k,v in files.items()),
  'native_manifest':ref(D/'framework-v3-native-manifest.json'),'acceptance_reuse':reuse,
  'template':ref(D/'native-template.json'),'parent_baseline_update_digest':baseline,
  'prior_parent':{k:old[k] for k in ['latest_full_state_source','latest_full_state_audit','latest_archive_catalog']},
  'original_scientific_sources_unchanged_except_bound_stage_dispatch':len(unchanged),
  'storage_profile':ref(D/'SERVER_STORAGE_PROFILE.json'),'storage_validator':ref(R/'ptcg_lab/storage_profile.py')})
 print(json.dumps({'frozen':True,'source_count':len(files),'raw_source_bytes':sum(map(len,files.values())),
   'source_base64_estimate':sum((len(v)+2)//3*4+len(k)+110 for k,v in files.items()),'latest_parent_unique':407152}))

if __name__=='__main__':main()
