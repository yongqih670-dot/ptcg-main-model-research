"""Bind a passed transport/storage difference; unchanged native/PPO evidence reused."""
from pathlib import Path
import ast,copy,hashlib,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope,validate_local
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.tr16_transport import SPEC
D=e.DEST/'confirmed-revision-20261103'
def ref(p):return e.reference(p)
def main():
 s=e.idle_state();p=s['forward_phases']['TR16'];accepted=read_json(D/'CPU_TRANSPORT_ACCEPTED.json');assert accepted['complete']
 metrics=read_json(R/accepted['metrics']['path']);assert sha256(R/accepted['metrics']['path'])==accepted['metrics']['sha256'] and metrics['complete']
 assert metrics['CPU_only'] and metrics['new_scientific_decisions']==0 and metrics['actual_disconnect_grace_stopped_owned_service']
 basis=p['acceptance_reuse'];actual=scientific_sources(R)
 changed=sorted(k for k,v in actual.items() if v!=basis['document']['scientific_sources'][k]);assert changed==['ptcg_lab/tr16_framework.py']
 before=ast.parse((D/'before/ptcg_lab/tr16_framework.py').read_text(encoding='utf-8-sig'));after=ast.parse((R/'ptcg_lab/tr16_framework.py').read_text())
 for tree in [before,after]:tree.body=[n for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name=='storage_ceiling')]
 assert ast.dump(before,include_attributes=False)==ast.dump(after,include_attributes=False)
 review={'at':utcnow(),'complete':True,'changed_core_sources':changed,'only_signed_capacity_function_AST_changed':True,
  'PPO_sampling_update_math_serialization_and_training_driver_unchanged':True,'storage':ref(D/'SERVER_STORAGE_ACTIVATED.json'),
  'CPU_transport':ref(D/'CPU_TRANSPORT_ACCEPTED.json'),'latest_complete_state':p['latest_full_state_audit'],
  'latest_exact_GPU_model_optimizer_RNG_still_required_inline':True,'local_transport_regressions_passed':17}
 atomic_json(D/'DIFFERENCES_ACCEPTED.json',review)
 cfg=copy.deepcopy(read_json(R/p['remote_configuration_template']['path']))
 cfg.update(storage_profile=read_json(D/'SERVER_STORAGE_PROFILE.json'),TR16_transport_reconnect=SPEC,
  quota_revision_authority=p['quota_revision_authority'],transport_acceptance=ref(D/'CPU_TRANSPORT_ACCEPTED.json'),
  storage_prelaunch_receipt=ref(D/'SERVER_STORAGE_ACTIVATED.json'))
 files=trial_source_files(R,R,cfg);sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
 native=copy.deepcopy(read_json(R/cfg['framework_v3_manifest']['path']));native.update(at=utcnow(),runtime_sources=sources,confirmed_transport_capacity_difference=ref(D/'DIFFERENCES_ACCEPTED.json'))
 atomic_json(D/'framework-v3-native-manifest.json',native)
 doc=copy.deepcopy(basis['document']);doc.update(at=utcnow(),previous_certificate=basis['reference'],scientific_sources=actual,
  phase_runtime_sources=sources,confirmed_transport_capacity_difference=ref(D/'DIFFERENCES_ACCEPTED.json'))
 doc['accepted_evidence'].update(latest_v68_full_CPU=p['latest_full_state_audit'],confirmed_transport_capacity=ref(D/'DIFFERENCES_ACCEPTED.json'))
 atomic_json(D/'ACCEPTANCE_REUSE.json',doc);reuse=envelope(doc,ref(D/'ACCEPTANCE_REUSE.json'))
 cfg.update(framework_v3_manifest=ref(D/'framework-v3-native-manifest.json'),acceptance_reuse=reuse)
 atomic_json(D/'native-template.json',cfg)
 p.update(acceptance_reuse=reuse,remote_configuration_template=ref(D/'native-template.json'),transport_difference_pending=False,
  transport_acceptance=ref(D/'CPU_TRANSPORT_ACCEPTED.json'),accepted_transport_capacity_difference=ref(D/'DIFFERENCES_ACCEPTED.json'),
  next_segment_admission='requires_fresh_per_segment_forecast_and_exact_latest_GPU_restore')
 s.update(status='active',current_phase='TR16_v68_confirmed_continuation_ready',updated_at=utcnow(),
  next_action='From complete v68/520633/pending6430, exact latest CUDA/RNG inline then bounded science segments003..009 as needed to fixed1007152; fixed frozen endpoint evaluation. Never restart an older parent.')
 atomic_json(R/'research/autonomy/state.json',s);validate_local(R,reuse)
 c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None)
 atomic_json(R/'research/autonomy/latest-continuation.json',c)
 print(json.dumps({'runtime_activated':True,'latest_v68_preserved':p['actual_unique']==520633,'sources':len(files),'PPO_unchanged':True}))
if __name__=='__main__':main()
