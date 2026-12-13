"""Freeze the independently authorized bounded stage before scientific work."""
from pathlib import Path
import copy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
from ptcg_lab.tr14_scope import AUTH,BASE,TARGET
from ptcg_lab.tr14_acceptance_reuse import scientific_sources,envelope,validate_local
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
def ref(p):
 p=Path(p);p=p if p.is_absolute() else ROOT/p
 return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
state=read_json(ROOT/'research/autonomy/state.json');old=state['forward_phases']['TR13']
assert old['status']=='complete' and old['actual_unique']==BASE and old['latest_pending_decisions']==0
assert read_json(D/'PHASE_DIFFERENCE_ACCEPTED.json')['complete']
training=read_json(ROOT/'research/autonomy/TR13-training-frozen.json')
training.update(hypothesis_id='TR14',target_decisions=TARGET,decision_milestones=[TARGET],
 primary_change='Additional100000 effective unique first-epoch decisions from complete TR13 v28; frozen PPO/opponents/seed/precision.',
 success_criteria='Stop at fixed whole-update endpoint306957; full latest recovery/archive and frozen independent endpoint evaluation.')
tp=ROOT/'research/autonomy/TR14-training-frozen.json';assert not tp.exists();atomic_json(tp,training)
primary='runs/'+old['evaluation_runs']['primary'];development='runs/'+old['evaluation_runs']['development']
pc=read_json(ROOT/primary/'config.json');dc=read_json(ROOT/development/'config.json')
parents=read_series(ROOT/primary/'series.jsonl');panel=read_series(ROOT/development/'series.jsonl')
assert len(parents)==1600 and sum(r['candidate_seat']==0 for r in parents)==800
cells=dc['matchups'];assert len(cells)==8 and len(panel)==800
for cell in cells:
 rows=[r for r in panel if r['cell_id']==cell['cell_id']]
 assert len(rows)==100 and sum(r['candidate_seat']==0 for r in rows)==50
for row in parents+panel:
 assert row['statuses']==['DONE','DONE'] and not row['error'] and row['policy_invalid_count']==0 and row['internal_random_fallback_count']==0
frozen={'at':utcnow(),'phase':'TR14','training_started':False,
 'primary_reference':{'BO3':1600,'candidate_seats':[800,800],'cell':'endpoint-vs-ppo','config':ref(primary+'/config.json'),'rows':ref(primary+'/series.jsonl')},
 'development_reference':{'BO3':800,'config':ref(development+'/config.json'),'rows':ref(development+'/series.jsonl')},
 'endpoint_primary_cell':dict(pc['matchups'][0],candidate='FIXED_TR14_ENDPOINT_TO_BE_HASH_BOUND_AFTER_VOLUME_COMPLETION'),
 'endpoint_development_cells':[dict(c,candidate='FIXED_TR14_ENDPOINT_TO_BE_HASH_BOUND_AFTER_VOLUME_COMPLETION') for c in cells],
 'new_endpoint_reliability_BO3':50,'new_endpoint_BO3_total':2450,'policy_seed':2026103000,'bootstrap_samples':20000,'bootstrap_seed':2026103001,
 'primary_gate':{'gain_at_least':.05,'95CI_lower_strictly_positive':True},'native_environment_seed_not_exposed':True,
 'unpaired_complete_BO3_bootstrap':True,'no_sample_extension_checkpoint_selection_final_pool_or_automatic_promotion':True}
fp=ROOT/'research/autonomy/TR14_EVALUATION_FROZEN.json';atomic_json(fp,frozen)
protocol={'schema':1,'hypothesis_id':'TR14','authority':AUTH,'scientific_parent':'TR13 version28','parent_unique':BASE,'parent_updates':28,
 'scientific_source_run_id':old['latest_full_state_source'],'parent_full_recovery':old['latest_full_state_audit'],
 'additional_unique':100000,'absolute_target':TARGET,'inherited_pending':0,'accounting':'unique_successful_first_epoch_coverage_v1',
 'whole_BO3_update_overshoot_reported':True,'only_scientific_variable':'further training amount','training':ref(tp),'evaluation':ref(fp),
 'checkpoint_profile':ref('research/autonomy/framework-v2-checkpoint-cadence.json'),
 'GPU_hours_max':16,'CPU_hours_max':6,'combined_hours_max':22,'raw_limits':{'training_run_ids':2,'evaluation_run_ids':3,'engineering_run_ids':3},
 'job_limits':{'training_net_seconds':28800,'evaluation_seconds':21600,'engineering_seconds':1800,'attempts_per_raw':1},
 'budget_from_existing_ordinary_project_allowance_only':True,'protected_final_GPU_hours':8,'protected_final_CPU_hours':12,'protected_final_raw':6,
 'single_GPU_capacity_sharing':{'indices':[4,5,6,7],'CPU_choices':[4,2,1],'memory_GiB':48,'GPU_target_GiB':10},
 'local_capacity':{'hard_GiB':200,'warning_GiB':160,'free_GiB_min':20},'server_capacity':{'hard_GiB':80,'warning_GiB':64,'free_GiB_min':20},
 'prior_acceptance_reused_latest_state_only':True,'TR13_closed_history_preserved':True,'full_data_GitHub_upload':False,'no_promotion_submission_final_pool':True}
pp=ROOT/'research/autonomy/TR14_PROTOCOL.json';atomic_json(pp,protocol)
basis=old['acceptance_reuse'];doc=copy.deepcopy(basis['document'])
actual=scientific_sources(ROOT);previous=dict(doc['scientific_sources']);assert previous.pop('ptcg_lab/tr13_train.py')==sha256(ROOT/'ptcg_lab/tr13_train.py')
assert {k:v for k,v in actual.items() if k!='ptcg_lab/tr14_train.py'}==previous
doc.update(at=utcnow(),authority=AUTH,previous_certificate=basis['reference'],scientific_sources=actual,training_config=training,
 phase_metadata_difference=ref(D/'scientific-adapter-difference.json'),latest_parent_full_recovery=old['latest_full_state_audit'])
doc['collector_runtime_sources']={k:sha256(ROOT/k) for k in doc['collector_runtime_sources']}
runtime=['tr14_train','tr14_prepare','tr14_source','tr14_scope','tr14_cold_recovery','tr14_acceptance_reuse','server_trial_worker','server_trial_agent','active_clock','archive_outbox']
doc['phase_runtime_sources']={'ptcg_lab/'+n+'.py':sha256(ROOT/'ptcg_lab'/(n+'.py')) for n in runtime}
doc['accepted_evidence'].update(TR14_metadata_boundary=ref(D/'PHASE_DIFFERENCE_ACCEPTED.json'),latest_v28_full_archive=old['latest_full_state_audit'])
cert=D/'SEGMENT_ACCEPTANCE_REUSE.json';atomic_json(cert,doc);scope=envelope(doc,ref(cert));validate_local(ROOT,scope)
config=read_json(ROOT/old['remote_configuration_template']['path'])
config.pop('TR13_authorization',None);config.pop('acceptance_identity',None)
config.update(hypothesis_id='TR14',budget_hypothesis_id='TR14',forward_phase='TR14',TR14_authorization=AUTH,check_variant='tr14_native',
 training_config_template=tp.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(tp),
 training_wall_seconds=28800,maximum_attempts=1,workers=1,engineering_only=False,parent_acceptance_only=False,no_training_updates=False,
 require_exact_restored_GPU_state=True,GPU_cursor_difference_required=False,acceptance_reuse=scope,
 source_run_id=old['latest_full_state_source'],source_state_audit=old['latest_full_state_audit'],evaluation_protocol=ref(fp))
probe=read_json(D/'readonly-capacity.json');choices={int(row.split(',')[0]):[x.strip() for x in row.split(',')] for row in probe['server']['GPU']}
row=next(choices[i] for i in [7,6,4,5] if int(choices[i][3])>=6144)
config.update(gpu_index=int(row[0]),gpu_uuid=row[1],gpu_preflight_evidence=ref(D/'readonly-capacity.json'))
config['source_league_sha256']=sha256(ROOT/'runs'/old['latest_full_state_source']/'remote-results/league.json')
cp=D/'configuration-template.json';atomic_json(cp,config)
phase={'authority':AUTH,'status':'preparing','protocol':ref(pp),'GPU_hours_max':16,'CPU_hours_max':6,'combined_hours_max':22,
 'raw_limits':protocol['raw_limits'],'training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],
 'latest_full_state_source':old['latest_full_state_source'],'latest_full_state_audit':old['latest_full_state_audit'],
 'latest_archive_catalog':old['latest_archive_catalog'],'accepted_sources':[old['accepted_sources'][-1]],
 'actual_unique':BASE,'actual_additional_unique':0,'latest_pending_decisions':0,'require_exact_restored_GPU_state':True,
 'evaluation_protocol':ref(fp),'acceptance_reuse':scope,'remote_configuration_template':ref(cp),
 'original_Goal_not_resumed':True,'local_start_artifact_GiB':probe['local_project_GiB'],'forecast_additional_local_GiB':12}
for key in ['native_GPU_acceptance','native_zero_run_id','GPU_cursor_difference','resource_authority','resource_profile','active_clock_authorization']:
 phase[key]=old[key]
atomic_json(D/'phase-prepared.json',phase)
atomic_json(ROOT/'research/autonomy/TR14-approved-configurations.json',{'authority':AUTH,'configs':{}})
print({'protocol_frozen':True,'GPU_hours':16,'CPU_hours':6,'target':TARGET,'evaluation_BO3':2450,'old_TR13_still_complete':True})
