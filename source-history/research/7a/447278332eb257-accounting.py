"""New revision expenses with unchanged, once-only sealed parent aggregate."""
import argparse,datetime,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def parent_hours(state=None):
 from performance_legacy import sha
 ref=read(ROOT/'PARENT_REFERENCE.json');parent=PROJECT/ref['parent_revision']
 for name,digest in ref['parent_sources'].items():
  if sha(parent/name)!=digest:raise ValueError('Sealed parent bytes changed: '+name)
 supplement=ref['superseded_unissued_revision'];sup=PROJECT/supplement['path']
 for name,digest in supplement['sources'].items():
  if sha(sup/name)!=digest:raise ValueError('Superseded unissued revision bytes changed')
 sealed=read(sup/'reports/FINAL_COST_LEDGER.json')
 invalid=ref['invalid_shared_revision'];failed=PROJECT/invalid['path']
 for name,digest in invalid['sources'].items():
  if sha(failed/name)!=digest:raise ValueError('Invalid V6 originals or fees changed')
 closed=read(failed/'reports/FINAL_COST_LEDGER.json')
 if ref['parent_pending_hours']!=closed['cumulative_unaggregated_prior_and_v6_hours'] or closed['parent_unchanged_hours']!=sealed['cumulative_unaggregated_prior_and_v5_hours'] or invalid['this_revision_hours']!=closed['this_revision_hours']:raise ValueError('Prior V4/V5/V6 fees cannot reset or double-count')
 state=read(PROJECT/'research/autonomy/state.json') if state is None else state
 if state['budget_used']!=ref['scientific_budget_used_at_parent_seal']:raise ValueError('Original controller budget changed; reconcile aggregation before a new job')
 latest=ref['latest_closed_revision'];prior=PROJECT/latest['path']
 for name,digest in latest['sources'].items():
  if sha(prior/name)!=digest:raise ValueError('Sealed V7 originals or costs changed')
 sealed7=read(prior/'reports/FINAL_COST_LEDGER.json')
 if sealed7['parent_unchanged_hours']!=ref['parent_pending_hours'] or sealed7['cumulative_unaggregated_prior_and_v7_hours']!=latest['cumulative_pending_hours']:raise ValueError('V7 once-only accounting differs')
 return dict(latest['cumulative_pending_hours'])
def pending():
 from performance_legacy import sha
 base=parent_hours();totals={k:v*3600 for k,v in base.items()};components=[]
 paths=sorted((ROOT/'reports').glob('preparation-*.json'))+sorted((ROOT/'reports').glob('job-*/receipt.json'))+sorted((ROOT/'reports').glob('SUPPLEMENTAL_*_COST*.json'))
 for path in paths:
  row=read(path);kind=row['kind'];seconds=row['charged_seconds']
  if kind not in totals or not math.isfinite(seconds) or seconds<0:raise ValueError('Invalid actual cost')
  totals[kind]+=seconds;components.append({'aggregation_id':row['aggregation_id'],'kind':kind,'seconds':seconds,'receipt':path.relative_to(ROOT).as_posix(),'sha256':sha(path),'included_in_total':True})
 if len({r['aggregation_id'] for r in components})!=len(components):raise ValueError('Duplicate cost aggregation IDs')
 return totals,components
def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Current bounded planning API required')
 state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget'];totals,_=pending()
 return {k:policy[k.lower()+'_job_wall_hours_max']-policy[k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-totals[k]/3600 for k in totals}
def snapshot(seal=False):
 from performance_legacy import sha
 if seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('All owned jobs must be terminal')
 totals,components=pending();base=parent_hours();ref=read(ROOT/'PARENT_REFERENCE.json')
 result={'aggregation_id':'framework-v8-reuse-A4-new-B4-all-expenses','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS_SNAPSHOT','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
  'cumulative_unaggregated_prior_and_v8_hours':{k:v/3600 for k,v in totals.items()},'parent_unchanged_hours':base,'this_revision_hours':{k:totals[k]/3600-base[k] for k in totals},'ordinary_hours_remaining':availability(planning_api_version=4),'components':components,
  'parent_aggregate':{'aggregation_id':read(PROJECT/ref['latest_closed_revision']['path']/'reports/FINAL_COST_LEDGER.json')['aggregation_id'],'reference_sha256':sha(ROOT/'PARENT_REFERENCE.json'),'latest_closed_cost_sha256':ref['latest_closed_revision']['sources']['reports/FINAL_COST_LEDGER.json'],'instruction':'Parent totals contain every sealed V4/V5/V6/V7 fee once. If the latest V7 cumulative aggregate was already imported, add only V8 this_revision_hours. If only an earlier parent was imported, reconcile explicit aggregation IDs; never skip V5-V7 or add any parent twice.'},
  'all_failed_stopped_and_successful_jobs_preserved':True,'wait_exemption_seconds':0,'science_credit':0,'global_ledger_modified':False,'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6}}
 target=ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')
 with target.open('x' if seal else 'w',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
 return result
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--seal',action='store_true');args=parser.parse_args();print(json.dumps({k:v for k,v in snapshot(args.seal).items() if k!='components'}))
