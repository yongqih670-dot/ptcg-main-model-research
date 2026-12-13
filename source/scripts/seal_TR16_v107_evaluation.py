"""Final independent record checks; preserve numeric statistics and all raw data."""
from pathlib import Path
import copy,json,shutil,sys
from collections import Counter
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
from ptcg_lab.tr16_scope import validate
BASE=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102';DEST=BASE/'v107-endpoint-evaluation-20261104'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR16'];policy=read_json(ROOT/'research/autonomy/policy.json')
assert not s.get('active_job') and not s.get('active_run_id') and p['endpoint_evaluation_complete']
assert p['no_further_training'] and p['no_further_experiments']
assert not (BASE/'executor.lock').exists() and not (ROOT/'research/autonomy/job.lock').exists()
identity=read_json(DEST/'ACTIVE_FINITE_EVALUATION.json')['process']
try:assert abs(psutil.Process(identity['pid']).create_time()-identity['created'])>1
except psutil.NoSuchProcess:pass
before=read_json(DEST/'before-evaluation/research/autonomy/state.json');before_policy=read_json(DEST/'before-evaluation/research/autonomy/policy.json')
assert policy['budget']==before_policy['budget']
assert p['training_run_ids']==before['forward_phases']['TR16']['training_run_ids']
assert p['engineering_run_ids']==before['forward_phases']['TR16']['engineering_run_ids']
assert s['budget_used']['gpu_job_wall_hours']==before['budget_used']['gpu_job_wall_hours']
assert s['budget_used']['executed_research_experiments']==before['budget_used']['executed_research_experiments']+3
report=read_json(ROOT/'research/autonomy/TR16-result.json');numeric=copy.deepcopy(report)
assert (report['endpoint_version'],report['actual_lineage_unique_decisions'],report['actual_additional_unique_decisions'])==(107,839120,431968)
assert report['classification']=='inconclusive' and not report['primary']['learning_signal_passed']
assert p['result']==ref(ROOT/'research/autonomy/TR16-result.json')
frozen=read_json(ROOT/p['evaluation_protocol']['path']);assert sha256(ROOT/p['evaluation_protocol']['path'])==p['evaluation_protocol']['sha256']
run_checks={};controlled_seconds=0
for label,rid in report['evaluation_runs'].items():
 run=ROOT/'runs'/rid;config=read_json(run/'config.json');rows=read_series(run/'series.jsonl');attempts=read_json(run/'attempts.json')
 expected={'reliability':50,'primary':1600,'development':800}[label]
 assert len(rows)==expected and len({row['series_id'] for row in rows})==expected
 assert Counter(row['candidate_seat'] for row in rows)==Counter({0:expected//2,1:expected//2})
 assert all(row['statuses']==['DONE','DONE'] and not row['error'] and not row['policy_invalid_count'] and not row['internal_random_fallback_count'] for row in rows)
 assert len(attempts)==1 and attempts[0]['status']=='completed' and attempts[0]['compute_kind']=='cpu'
 assert config['policy_seed']==frozen['policy_seed'] and config['evaluation_protocol']==p['evaluation_protocol']
 assert all(cell['candidate']['model_sha256']=='0ada280a371f7e59d948890016adf9f1e6bf05ebbc4e3bffc03f733947586707' for cell in config['matchups'])
 if label=='development':
  for cell in frozen['endpoint_development_cells']:
   selected=[row for row in rows if row['cell_id']==cell['cell_id']]
   assert len(selected)==100 and Counter(row['candidate_seat'] for row in selected)==Counter({0:50,1:50})
 controlled_seconds+=attempts[0]['seconds']
 run_checks[label]={'run_id':rid,'complete_BO3':expected,'seats':dict(Counter(row['candidate_seat'] for row in rows)),
  'config':ref(run/'config.json'),'rows':ref(run/'series.jsonl'),'attempt':ref(run/'attempts.json'),
  'zero_errors_invalid_actions_and_internal_fallbacks':True}
for name in ('primary_reference','development_reference'):
 for kind in ('rows','config'):
  source=frozen[name][kind];assert sha256(ROOT/source['path'])==source['sha256']
manifest=read_json(BASE/'executor-source-manifest.json');assert all(sha256(ROOT/name)==digest for name,digest in manifest['files'].items())
training=read_json(ROOT/'runs/20261104T053354Z_tr16-s008_3c5203/config.json')
try:validate(ROOT,training,s)
except ValueError:pass
else:raise AssertionError('Training must remain closed')
report_path=ROOT/'research/autonomy/TR16_ANALYSIS.md';backup=DEST/'analysis-before-unit-clarification.md';assert not backup.exists();shutil.copyfile(report_path,backup)
text=report_path.read_text(encoding='utf-8');main=report['primary'];panel=report['development']
for item in (main,panel):
 text=text.replace(f"差值 {item['gain']:+.4%}，95% CI [{item['ci95'][0]:+.4%}, {item['ci95'][1]:+.4%}]",
  f"差值 {item['gain']*100:+.4f} 个百分点，95% CI [{item['ci95'][0]*100:+.4f}, {item['ci95'][1]*100:+.4f}] 个百分点")
report_path.write_text(text,encoding='utf-8')
p['analysis_report']=ref(report_path)
summary_path=ROOT/p['final_summary']['path'];summary=read_json(summary_path)
summary['analysis']=p['analysis_report']
summary.update(complete_BO3_verified=2450,all_evaluation_errors_invalid_actions_internal_fallbacks=0,
 final_state='no_active_controller_or_job_training_stays_stopped',
 CPU_controlled_evaluation_seconds=controlled_seconds,
 total_CPU_job_hours_increment_including_preparation_analysis_and_failed_launcher=s['budget_used']['cpu_job_wall_hours']-before['budget_used']['cpu_job_wall_hours'],
 all_GPU_charges_and_all_numeric_caps_unchanged=True,
 failure_diagnosis_stop_summary=p['stop_diagnosis_summary'])
atomic_json(summary_path,summary);p['final_summary']=ref(summary_path)
assert report==numeric and sha256(ROOT/'research/autonomy/TR16-result.json')==p['result']['sha256']
atomic_json(ROOT/'research/autonomy/state.json',s)
cp=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cp)
c.update(at=utcnow(),TR16=p,TR16_final_summary=p['final_summary'],TR16_analysis_report=p['analysis_report'],
 budget_snapshot=s['budget_used'],scale_ledger=ref(ROOT/'research/autonomy/CURRENT_VOLUME.json'),
 remote_job_status='historical_terminal_only_no_active_server_job',observed_active_stage='endpoint_evaluation_complete')
atomic_json(cp,c)
receipt={'at':utcnow(),'complete':True,'endpoint':{'version':107,'actual_unique':839120,'stage_unique':431968},
 'result':p['result'],'analysis':p['analysis_report'],'summary':p['final_summary'],
 'new_evaluation_BO3':2450,'reused_parent_BO3':2400,'runs':run_checks,
 'all_frozen_input_full_hashes_matched':True,'production_sources_unchanged':True,
 'training_gate_closed':True,'controller_and_job_terminal':True,'all_original_training_recovery_data_retained':True,
 'GPU_budget_unchanged':True,'raw_counter_increment':3,'numeric_budget_caps_unchanged':True,
 'CPU_controlled_evaluation_seconds':controlled_seconds,'budget_after_all_controller_accounting':s['budget_used'],
 'stats_and_thresholds_unchanged_during_final_seal':True}
atomic_json(DEST/'FINAL_EVALUATION_ACCEPTED.json',receipt)
with (ROOT/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as stream:
 stream.write('\n2026-11-04 v107 endpoint evaluation completed: all2450 new BO3 valid, parent2400 reused, original frozen statistics/gates unchanged. Primary60.625%->62.3125%, gain+1.6875pp,95%CI[-1.75,+5.125]pp: inconclusive. Eight-opponent descriptive panel68.875%->75.0%,gain+6.125pp. Training remains stopped at registeredv107/839120/+431968; no further experiment/promotion/submission. Result: TR16-result.json; analysis: TR16_ANALYSIS.md; final summary: TR16-v107-evaluation-summary.json. Full data stays local/server; original Goal untouched.\n')
with (ROOT/'AGENTS.md').open('a',encoding='utf-8') as stream:
 stream.write('\n2026-11-04 closure: TR16 v107/839120/+431968 frozen2450BO3 endpoint evaluation completed and accepted, classification inconclusive. No active task or further training/evaluation authorized. See state/latest-continuation and research/autonomy/TR16-v107-evaluation-summary.json.\n')
print(json.dumps({'accepted':True,'complete_BO3':2450,'classification':report['classification'],
 'primary_gain_percentage_points':main['gain']*100,'primary_CI95_percentage_points':[x*100 for x in main['ci95']],
 'development_gain_percentage_points':panel['gain']*100,'CPU_controlled_minutes':controlled_seconds/60,
 'summary':p['final_summary'],'analysis':p['analysis_report']},ensure_ascii=False))
