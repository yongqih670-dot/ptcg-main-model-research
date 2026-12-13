"""Activate only the native capacity configuration after the zero-GPU boundary."""
from pathlib import Path
import ast,copy,hashlib,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102';F=D/'checkpoint-capacity-repair'
def ref(p):return {'path':Path(p).relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 s=read_json(R/'research/autonomy/state.json');p=s['forward_phases']['TR16']
 assert not s.get('active_job') and not s.get('active_run_id') and not p['training_run_ids']
 assert not (D/'executor.lock').exists() and len(p['engineering_run_ids'])==2
 validate_no_unreconciled_remote(R,s)
 rid=p['engineering_run_ids'][-1];run=R/'runs'/rid;metrics=read_json(run/'metrics.json');attempts=read_json(run/'attempts.json')
 assert attempts[-1]['status']=='completed' and metrics['parent_acceptance_passed'] and metrics['optimizer_steps_executed']==0
 cold=read_json(run/'remote-results/framework-v2-cold-recovery.json')
 assert cold['complete'] and cold['latest_only'] and cold['two_recovery_points_retained']
 for name in ['research/autonomy/state.json','scripts/TR16_finite_executor.py','ptcg_lab/server_trial.py']:
  b=F/'before'/name;b.parent.mkdir(parents=True,exist_ok=True)
  if not b.exists():b.write_bytes((R/name).read_bytes())
 review=read_json(F/'CANDIDATE_REVIEW.json');assert review['PPO_sampling_optimizer_and_numeric_AST_unchanged']
 for name,row in review['files'].items():
  candidate=F/'candidate'/name;assert sha256(candidate)==row['candidate'] and sha256(R/name)==row['before']
  (R/name).write_bytes(candidate.read_bytes())
 # Local-only capacity acceptance is deliberately absent from the GPU package.
 path=R/'ptcg_lab/server_trial.py';text=path.read_text(encoding='utf-8')
 text=text.replace("'ptcg_lab/tr16_archive_audit.py','ptcg_lab/tr16_analysis.py'):","'ptcg_lab/tr16_archive_audit.py','ptcg_lab/tr16_analysis.py','ptcg_lab/tr16_capacity_difference.py'):")
 path.write_text(text,encoding='utf-8')
 from ptcg_lab.server_trial import trial_source_files
 from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope
 old_template=read_json(R/p['remote_configuration_template']['path']);cfg=copy.deepcopy(old_template)
 files=trial_source_files(R,R,cfg);sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
 native=copy.deepcopy(read_json(R/cfg['framework_v3_manifest']['path']))
 native.update(at=utcnow(),runtime_sources=sources,forward_native_capacity_configuration=ref(F/'CANDIDATE_REVIEW.json'))
 atomic_json(F/'framework-v3-native-manifest.json',native)
 doc=copy.deepcopy(p['acceptance_reuse']['document'])
 doc.update(at=utcnow(),scientific_sources=scientific_sources(R),phase_runtime_sources=sources,
  basis_before_native_capacity=p['acceptance_reuse']['reference'],latest_TR16_GPU_evidence=ref(run/'metrics.json'),
  native_capacity_configuration_difference=ref(F/'CANDIDATE_REVIEW.json'))
 doc['driver_translation'].update(capacity_keyword_only_beyond_stage_translation=True,
  PPO_numeric_AST_unchanged=True,TR16_driver_sha256=sha256(R/'ptcg_lab/tr16_train.py'))
 doc['accepted_evidence']['latest_TR16_zero_GPU']=ref(run/'metrics.json')
 atomic_json(F/'ACCEPTANCE_REUSE.json',doc);reuse=envelope(doc,ref(F/'ACCEPTANCE_REUSE.json'))
 cfg.update(framework_v3_manifest=ref(F/'framework-v3-native-manifest.json'),acceptance_reuse=reuse)
 atomic_json(F/'native-template.json',cfg)
 p.update(remote_configuration_template=ref(F/'native-template.json'),acceptance_reuse=reuse,
  latest_parent_GPU_run=rid,latest_parent_acceptance_pending=True,
  native_capacity_difference_pending=True,native_capacity_candidate_review=ref(F/'CANDIDATE_REVIEW.json'))
 s['current_phase']='TR16_native_capacity_and_archive_difference';s['updated_at']=utcnow()
 atomic_json(R/'research/autonomy/state.json',s)
 c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),TR16=p,current_phase=s['current_phase'],budget_snapshot=s['budget_used'])
 atomic_json(R/'research/autonomy/latest-continuation.json',c)
 atomic_json(F/'RUNTIME_CONFIGURATION_ACTIVATED.json',{'at':utcnow(),'complete':True,'no_science_started':True,
  'latest_GPU_and_cold_evidence':ref(run/'metrics.json'),'source_count':len(files),'native_manifest':ref(F/'framework-v3-native-manifest.json'),
  'new_reuse':reuse['reference'],'only_capacity_configuration_no_PPO_numeric_change':True,
  'actual_CPU_capacity_gate_pending':True})
 print({'activated_capacity_candidates':True,'source_count':len(files),'prior_zero_GPU':rid})
if __name__=='__main__':main()
