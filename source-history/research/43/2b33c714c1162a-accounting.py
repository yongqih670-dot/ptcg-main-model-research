"""One lineage, all preparation included, protected final budgets unchanged."""
import datetime,json,math,pathlib
from round_scope import ROOT,PROJECT,read,sha,save
def totals():
 ref=read(ROOT/'PARENT_REFERENCE.json');parent=PROJECT/ref['latest_closed_revision']
 if sha(parent/'reports/FINAL_COST_LEDGER.json')!=ref['latest_cost_sha256']:raise ValueError('Closed parent cost changed')
 s=read(PROJECT/'research/autonomy/state.json')
 if s['budget_used']!=ref['science_budget_used']:raise ValueError('Original scientific ledger changed')
 paid={'CPU':0.,'GPU':0.};rows=[]
 for p in sorted((ROOT/'reports').glob('preparation-*.json'))+sorted((ROOT/'reports').glob('job-*/receipt.json'))+sorted((ROOT/'reports').glob('case-*/CPU_ARCHIVE_COST.json'))+sorted((ROOT/'reports').glob('supplemental-cost-*.json')):
  x=read(p);seconds=x['charged_seconds'];kind=x['kind']
  if kind not in paid or not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or seconds<0:raise ValueError('Invalid fee')
  paid[kind]+=seconds;rows.append({'aggregation_id':x['aggregation_id'],'kind':kind,'seconds':seconds,'receipt':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
 if len(rows)!=len({x['aggregation_id'] for x in rows}):raise ValueError('Duplicate fee IDs')
 return ref,paid,rows
def available(active_CPU_seconds=0,active_GPU_seconds=0):
 ref,paid,_=totals();p=read(PROJECT/'research/autonomy/policy.json')['budget'];used=ref['science_budget_used'];pending=ref['latest_pending_hours']
 result={k:(p[k.lower()+'_job_wall_hours_max']-p[k.lower()+'_job_wall_hours_reserved_final']-used[k.lower()+'_job_wall_hours']-pending[k])*3600-paid[k] for k in paid}
 if (ROOT/'B4_AUTHORITY.json').exists():
  from round_scope import authority
  authority();scope=read(ROOT/'B4_SCOPE.json');result={k:min(result[k],scope['CPU_total_seconds_max' if k=='CPU' else 'GPU_total_seconds_max']-scope['CPU_prior_same_authorized_round_seconds' if k=='CPU' else 'GPU_prior_same_authorized_round_seconds']-paid[k]) for k in paid}
 result['CPU']-=active_CPU_seconds;result['GPU']-=active_GPU_seconds
 return result
def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Bounded API version required')
 return {k:v/3600 for k,v in available().items()}
def snapshot(seal=False):
 ref,paid,rows=totals();a=available()
 if min(a.values())<0 or seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Budget or active-job final seal guard')
 result={'status':'SEALED' if seal else 'PREPARING','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'parent_cost_sha256':ref['latest_cost_sha256'],'this_revision_seconds':paid,'components':rows,'cumulative_pending_hours':{k:ref['latest_pending_hours'][k]+paid[k]/3600 for k in paid},'available_seconds':a,'science_state_unchanged':True,'all_historical_fees_retained_once':True}
 if seal:save(ROOT/'reports/FINAL_COST_LEDGER.json',result)
 else:(ROOT/'reports/CURRENT_COST_LEDGER.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 return result
