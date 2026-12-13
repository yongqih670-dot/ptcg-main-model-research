"""Carry the unused original4.5CPUh into necessary support; GPU allowance0."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CODE='''import argparse,datetime,hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parent_hours(state=None):
 ref=read(ROOT/'PARENT_REFERENCE.json');latest=ref['latest_closed_revision'];old=PROJECT/latest['path']
 for name,digest in latest['sources'].items():
  if sha(old/name)!=digest:raise ValueError('Sealed V10 original/fee changed')
 ledger=read(old/'reports/FINAL_COST_LEDGER.json')
 if ledger['cumulative_unaggregated_prior_and_v10_hours']!=latest['cumulative_pending_hours']:raise ValueError('Parent aggregate differs')
 state=read(PROJECT/'research/autonomy/state.json') if state is None else state
 if state['budget_used']!=ref['scientific_budget_used_at_parent_seal']:raise ValueError('Original controller budget changed')
 return dict(latest['cumulative_pending_hours'])
def pending():
 base=parent_hours();totals={k:v*3600 for k,v in base.items()};rows=[]
 for p in sorted((ROOT/'reports').glob('preparation-*.json'))+sorted((ROOT/'reports').glob('job-*/receipt.json'))+sorted((ROOT/'reports').glob('SUPPLEMENTAL_*_COST*.json')):
  x=read(p);k=x['kind'];seconds=x['charged_seconds']
  if k not in totals or not math.isfinite(seconds) or seconds<0:raise ValueError('Invalid fee')
  totals[k]+=seconds;rows.append({'aggregation_id':x['aggregation_id'],'kind':k,'seconds':seconds,'receipt':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
 if len(rows)!=len({x['aggregation_id'] for x in rows}):raise ValueError('Duplicate fee IDs')
 return totals,rows
def global_availability():
 policy=read(PROJECT/'research/autonomy/policy.json')['budget'];state=read(PROJECT/'research/autonomy/state.json');totals,_=pending()
 if (policy['gpu_job_wall_hours_max'],policy['cpu_job_wall_hours_max'],policy['gpu_job_wall_hours_reserved_final'],policy['cpu_job_wall_hours_reserved_final'])!=(184,77,8,12):raise ValueError('Reconcile changed global policy before scoped support')
 return {k:(184 if k=='GPU' else 78)-policy[k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-v/3600 for k,v in totals.items()}
def scope_availability():
 totals,_=pending();base=parent_hours();ref=read(ROOT/'PARENT_REFERENCE.json')
 return {'CPU':(16200-ref['V10_CPU_seconds_already_charged'])/3600-(totals['CPU']/3600-base['CPU']),'GPU':0.}
def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Bounded planning API required')
 a=global_availability();b=scope_availability();return {k:min(a[k],b[k]) for k in a}
def snapshot(seal=False):
 if seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Active owned task')
 totals,rows=pending();base=parent_hours();global_remaining=global_availability();scoped=scope_availability()
 if seal and (min(global_remaining.values())<0 or scoped['CPU']<0):raise ValueError('Final or cumulative support reserve exceeded')
 x={'aggregation_id':'framework-v11-CPU-process-exit-support','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'parent_unchanged_hours':base,'this_revision_hours':{k:v/3600-base[k] for k,v in totals.items()},'cumulative_unaggregated_prior_and_v11_hours':{k:v/3600 for k,v in totals.items()},'ordinary_hours_remaining':global_remaining,'original_V10_cumulative_CPU_scope_remaining_hours':scoped['CPU'],'new_GPU_authority':False,'components':rows,'global_ledger_modified':False,'original_scoped_project_CPU_cap78_unchanged':True,'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},'science_credit':0}
 with (ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')).open('x' if seal else 'w',encoding='utf-8') as f:json.dump(x,f,indent=2)
 return x
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seal',action='store_true');a=p.parse_args();print(json.dumps(snapshot(a.seal)))
'''
(ROOT/'accounting.py').write_text(CODE,encoding='utf-8')
print('CPU-only cumulative original limit retained; GPU0 allowance.')
