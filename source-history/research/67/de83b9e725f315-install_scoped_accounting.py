"""No new GPU authority; new CPU3.25h stays inside original cumulative4.5h."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
code='''import argparse,datetime,hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parent_hours(state=None):
 ref=read(ROOT/'PARENT_REFERENCE.json');latest=ref['latest_closed_revision'];old=PROJECT/latest['path']
 for n,h in latest['sources'].items():
  if sha(old/n)!=h:raise ValueError('Sealed V11/earlier original or fee changed')
 ledger=read(old/'reports/FINAL_COST_LEDGER.json')
 if ledger['cumulative_unaggregated_prior_and_v11_hours']!=latest['cumulative_pending_hours']:raise ValueError('Parent aggregate differs')
 import importlib.util
 spec=importlib.util.spec_from_file_location('_sealed_v11_costs',old/'accounting.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 if ledger['parent_unchanged_hours']!=module.parent_hours():raise ValueError('V10/V11 parent fee chain differs')
 state=read(PROJECT/'research/autonomy/state.json') if state is None else state
 if state['budget_used']!=ref['scientific_budget_used_at_parent_seal']:raise ValueError('Original science ledger changed')
 return dict(latest['cumulative_pending_hours'])
def pending():
 totals={k:v*3600 for k,v in parent_hours().items()};rows=[]
 for p in sorted((ROOT/'reports').glob('preparation-*.json'))+sorted((ROOT/'reports').glob('job-*/receipt.json'))+sorted((ROOT/'reports').glob('SUPPLEMENTAL_*_COST*.json')):
  x=read(p);k=x['kind'];s=x['charged_seconds']
  if k not in totals or not math.isfinite(s) or s<0:raise ValueError('Invalid actual cost')
  totals[k]+=s;rows.append({'aggregation_id':x['aggregation_id'],'kind':k,'seconds':s,'receipt':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
 if len(rows)!=len({x['aggregation_id'] for x in rows}):raise ValueError('Duplicate fee IDs')
 return totals,rows
def global_availability():
 state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget'];totals,_=pending()
 if (policy['gpu_job_wall_hours_max'],policy['cpu_job_wall_hours_max'],policy['gpu_job_wall_hours_reserved_final'],policy['cpu_job_wall_hours_reserved_final'])!=(184,77,8,12):raise ValueError('Global policy changed; never add the scoped increment twice')
 return {k:(184 if k=='GPU' else 78)-policy[k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-v/3600 for k,v in totals.items()}
def scope_availability():
 totals,_=pending();base=parent_hours();spent={k:totals[k]/3600-base[k] for k in totals};ref=read(ROOT/'PARENT_REFERENCE.json')
 cpu=min(11700/3600,4.5-ref['V10_and_V11_CPU_hours_already_charged'])-spent['CPU']
 gpu=0.
 if (ROOT/'FORWARD_BENCHMARK_AUTHORITY.json').exists():
  from ticket_scope import validate_authority
  from shared_gpu_policy import require_authorization
  validate_authority(read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),sha(ROOT/'AUTHORITY.json'));require_authorization(ROOT)
  gpu=40800/3600-spent['GPU']
 return {'CPU':cpu,'GPU':gpu}
def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Bounded planning API required')
 a=global_availability();b=scope_availability();return {k:min(a[k],b[k]) for k in a}
def snapshot(seal=False):
 if seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Active owned job')
 totals,rows=pending();base=parent_hours();a=global_availability();b=scope_availability();ref=read(ROOT/'PARENT_REFERENCE.json')
 cumulative_cpu=ref['V10_and_V11_CPU_hours_already_charged']+totals['CPU']/3600-base['CPU']
 if seal and (min(a.values())<0 or min(b.values())<0 or cumulative_cpu>4.5):raise ValueError('Scoped or final reserve exceeded')
 x={'aggregation_id':'framework-v12-fixed-B4-after-process-exit-repair','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'parent_unchanged_hours':base,'this_revision_hours':{k:v/3600-base[k] for k,v in totals.items()},'cumulative_unaggregated_prior_and_v12_hours':{k:v/3600 for k,v in totals.items()},'ordinary_hours_remaining':a,'scope_hours_remaining':b,'V10_V11_V12_cumulative_CPU_hours':cumulative_cpu,'V10_V11_V12_cumulative_CPU_hours_max':4.5,'new_round_caps_seconds':{'GPU':40800,'CPU':11700},'scoped_project_CPU_cap_hours':78,'original_global_CPU_cap_hours':77,'components':rows,'global_ledger_modified':False,'all_failed_results_originals_and_fees_retained_once':True,'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},'science_credit':0}
 with (ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')).open('x' if seal else 'w',encoding='utf-8') as f:json.dump(x,f,indent=2)
 return x
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seal',action='store_true');a=p.parse_args();print(json.dumps(snapshot(a.seal)))
'''
(ROOT/'accounting.py').write_text(code,encoding='utf-8')
print('Fresh GPU authority absent; CPU11700s fits existing cumulative16200s and CPU78 cap.')
