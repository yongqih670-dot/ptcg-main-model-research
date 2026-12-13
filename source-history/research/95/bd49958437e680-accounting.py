"""New revision expenses with unchanged, once-only sealed parent aggregate."""
import argparse,datetime,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def parent_hours(state=None):
 from performance_legacy import sha
 ref=read(ROOT/'PARENT_REFERENCE.json')
 for name,digest in ref['parent_sources'].items():
  if sha(PROJECT/ref['parent_revision']/name)!=digest:raise ValueError('Historical A/qualification original changed')
 latest=ref['latest_closed_revision'];prior=PROJECT/latest['path']
 for name,digest in latest['sources'].items():
  if sha(prior/name)!=digest:raise ValueError('Sealed latest V9 proof/cost changed')
 old8=prior.parent/'v8_20261108_idle_GPU4';ref9=read(prior/'PARENT_REFERENCE.json')
 for name,digest in ref9['parent_sources'].items():
  if sha(old8/name)!=digest:raise ValueError('Sealed V8 originals or fees changed')
 ledger9=read(prior/'reports/FINAL_COST_LEDGER.json');ledger8=read(old8/'reports/FINAL_COST_LEDGER.json')
 if ledger9['parent_unchanged_hours']!=ledger8['cumulative_unaggregated_prior_and_v8_hours'] or ledger9['cumulative_unaggregated_prior_and_v9_hours']!=latest['cumulative_pending_hours']:raise ValueError('Prior costs cannot reset or double-count')
 # The unchanged V8 auditor validates its complete V4/V5/V6/V7 chain.
 import importlib.util
 spec=importlib.util.spec_from_file_location('_sealed_v8_accounting',old8/'accounting.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 if ledger8['parent_unchanged_hours']!=module.parent_hours():raise ValueError('Earlier parent aggregate differs')
 state=read(PROJECT/'research/autonomy/state.json') if state is None else state
 if state['budget_used']!=ref['scientific_budget_used_at_parent_seal']:raise ValueError('Original controller budget changed; reconcile first')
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
def global_availability():
 from ticket_scope import validate_authority
 from performance_legacy import sha
 authority=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json');validate_authority(authority,sha(ROOT/'AUTHORITY.json'))
 state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget'];totals,_=pending()
 if (policy['gpu_job_wall_hours_max'],policy['cpu_job_wall_hours_max'],policy['gpu_job_wall_hours_reserved_final'],policy['cpu_job_wall_hours_reserved_final'])!=(184,77,8,12):raise ValueError('Global policy changed; do not add the scoped increment twice')
 return {k:(184 if k=='GPU' else 78)-policy[k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-totals[k]/3600 for k in totals}

def scope_availability():
 totals,_=pending();base=parent_hours()
 return {k:maximum/3600-(totals[k]/3600-base[k]) for k,maximum in [('CPU',16200),('GPU',40800)]}

def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Current bounded planning API required')
 global_remaining=global_availability();scoped=scope_availability()
 return {k:min(global_remaining[k],scoped[k]) for k in scoped}
def snapshot(seal=False):
 from performance_legacy import sha
 if seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('All owned jobs must be terminal')
 totals,components=pending();base=parent_hours();ref=read(ROOT/'PARENT_REFERENCE.json')
 result={'aggregation_id':'framework-v10-reuse-A4-new-B4-all-expenses','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS_SNAPSHOT','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
  'cumulative_unaggregated_prior_and_v10_hours':{k:v/3600 for k,v in totals.items()},'parent_unchanged_hours':base,'this_revision_hours':{k:totals[k]/3600-base[k] for k in totals},'ordinary_hours_remaining':global_availability(),'scope_hours_remaining':scope_availability(),'new_round_caps_seconds':{'GPU':40800,'CPU':16200},'scoped_project_CPU_cap_hours':78,'original_global_CPU_cap_hours':77,'components':components,
  'parent_aggregate':{'aggregation_id':read(PROJECT/ref['latest_closed_revision']['path']/'reports/FINAL_COST_LEDGER.json')['aggregation_id'],'reference_sha256':sha(ROOT/'PARENT_REFERENCE.json'),'latest_closed_cost_sha256':ref['latest_closed_revision']['sources']['reports/FINAL_COST_LEDGER.json'],'instruction':'Parent totals contain every sealed V4/V5/V6/V7/V8/V9 fee once. If the latest V9 cumulative aggregate was already imported, add only V10 this_revision_hours. If only an earlier parent was imported, reconcile explicit aggregation IDs; never skip V5-V7 or add any parent twice.'},
  'all_failed_stopped_and_successful_jobs_preserved':True,'wait_exemption_seconds':0,'science_credit':0,'global_ledger_modified':False,'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6}}
 target=ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')
 with target.open('x' if seal else 'w',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
 return result
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--seal',action='store_true');args=parser.parse_args();print(json.dumps({k:v for k,v in snapshot(args.seal).items() if k!='components'}))
