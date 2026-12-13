"""Deduplicated lineage with CPU77; no closed-scope CPU78 increment reuse."""
import argparse,datetime,hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parent_hours(state=None):
 ref=read(ROOT/'PARENT_REFERENCE.json');closed=ref['latest_closed_revision'];old=PROJECT/closed['path']
 for n,h in closed['sources'].items():
  if sha(old/n)!=h:raise ValueError('Sealed V12 parent source/fees/stop record changed')
 if read(old/'reports/FINAL_COST_LEDGER.json')['cumulative_unaggregated_prior_and_v12_hours']!=closed['cumulative_pending_hours']:raise ValueError('Parent cumulative cost differs')
 state=read(PROJECT/'research/autonomy/state.json') if state is None else state
 if state['budget_used']!=ref['scientific_budget_used_at_parent_seal']:raise ValueError('Original science ledger changed')
 return dict(closed['cumulative_pending_hours'])
def pending():
 totals={k:v*3600 for k,v in parent_hours().items()};rows=[]
 for p in sorted((ROOT/'reports').glob('preparation-*.json'))+sorted((ROOT/'reports').glob('job-*/receipt.json'))+sorted((ROOT/'reports').glob('SUPPLEMENTAL_*_COST*.json')):
  x=read(p);kind=x['kind'];s=x['charged_seconds']
  if kind not in totals or not isinstance(s,(int,float)) or not math.isfinite(s) or s<0:raise ValueError('Invalid cost')
  totals[kind]+=s;rows.append({'aggregation_id':x['aggregation_id'],'kind':kind,'seconds':s,'receipt':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
 if len(rows)!=len({x['aggregation_id'] for x in rows}):raise ValueError('Duplicate cost ids')
 return totals,rows
def global_availability():
 p=read(PROJECT/'research/autonomy/policy.json')['budget'];s=read(PROJECT/'research/autonomy/state.json');totals,_=pending()
 if (p['gpu_job_wall_hours_max'],p['cpu_job_wall_hours_max'],p['gpu_job_wall_hours_reserved_final'],p['cpu_job_wall_hours_reserved_final'])!=(184,77,8,12):raise ValueError('Original budget changed')
 return {k:p[k.lower()+'_job_wall_hours_max']-p[k.lower()+'_job_wall_hours_reserved_final']-s['budget_used'][k.lower()+'_job_wall_hours']-totals[k]/3600 for k in totals}
def scope_availability():
 totals,_=pending();base=parent_hours();own={k:totals[k]-base[k]*3600 for k in totals};gpu=0.
 if (ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json').exists():
  from lifecycle_scope import authority
  authority(ROOT);gpu=(10200-own['GPU'])/3600
 return {'CPU':(7200-own['CPU'])/3600,'GPU':gpu}
def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Bounded planning API required')
 a=global_availability();b=scope_availability();return {k:min(a[k],b[k]) for k in a}
def snapshot(seal=False):
 totals,rows=pending();base=parent_hours();own={k:totals[k]/3600-base[k] for k in totals};a=global_availability();b=scope_availability()
 if seal and ((PROJECT/'research/autonomy/job.lock').exists() or min(a.values())<0 or min(b.values())<0):raise ValueError('Active job or exhausted protected budget')
 x={'status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS','aggregation_id':'framework-v13-one-full-B-lifecycle','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'parent_unchanged_hours':base,'this_revision_hours':own,'cumulative_unaggregated_prior_and_v13_hours':{k:v/3600 for k,v in totals.items()},'ordinary_hours_remaining':a,'scope_hours_remaining':b,'components':rows,'CPU77_no_closed78_increment_reused':True,'new_scope_caps_seconds':{'GPU':10200,'CPU':7200},'global_scientific_ledger_modified':False,'all_historical_failures_and_fees_retained_once':True,'science_credit':0}
 with (ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')).open('x' if seal else 'w',encoding='utf-8') as f:json.dump(x,f,indent=2)
 return x
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seal',action='store_true');a=p.parse_args();print(json.dumps(snapshot(a.seal)))
