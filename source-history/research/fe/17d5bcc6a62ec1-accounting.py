"""Append-only source expenses; independent aggregate for original controller."""
import argparse,datetime,json
from pathlib import Path
from performance import ROOT,read,sha
PROJECT=ROOT.parents[4]
def pending():
 totals={'CPU':1.6655555555555555*3600,'GPU':.0881074999999934*3600};components=[]
 for path in sorted((ROOT/'reports').glob('preparation-*.json')):
  row=read(path);totals['CPU']+=row['charged_seconds'];components.append({'aggregation_id':row['aggregation_id'],'kind':'CPU','seconds':row['charged_seconds'],'receipt':path.relative_to(ROOT).as_posix(),'sha256':sha(path),'included_in_total':True})
 for path in sorted((ROOT/'reports').glob('job-*/receipt.json')):
  row=read(path);totals[row['kind']]+=row['charged_seconds'];components.append({'aggregation_id':row['aggregation_id'],'kind':row['kind'],'seconds':row['charged_seconds'],'receipt':path.relative_to(ROOT).as_posix(),'sha256':sha(path),'included_in_total':True,'terminal_proven':row['terminal_proven']})
 return totals,components
def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Stale ticket planner: reload version4 after full-size original-case archive acceptance before freezing new benchmark tickets')
 state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget'];totals,_=pending()
 return {kind:policy[kind.lower()+'_job_wall_hours_max']-policy[kind.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][kind.lower()+'_job_wall_hours']-totals[kind]/3600 for kind in ('CPU','GPU')}
def snapshot(seal=False):
 totals,components=pending();state=read(PROJECT/'research/autonomy/state.json');now=datetime.datetime.now(datetime.timezone.utc).isoformat()
 if seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Do not seal while a controlled job remains active')
 result={'aggregation_id':'framework-v4-20261107-all-expenses','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS_SNAPSHOT',
         'observed_at':now,'cumulative_unaggregated_prior_and_v4_hours':{k:v/3600 for k,v in totals.items()},'prior_versions_unchanged_hours':{'CPU':1.6655555555555555,'GPU':.0881074999999934},
         'this_revision_hours':{'CPU':totals['CPU']/3600-1.6655555555555555,'GPU':totals['GPU']/3600-.0881074999999934},'ordinary_hours_remaining':availability(planning_api_version=4),
         'components':components,'local_light_test_receipts_included_in_conservative_preparation_not_added_twice':True,'preparation_concurrent_remote_jobs_conservatively_double_charged':True,
         'all_failed_stopped_prelaunch_and_successful_jobs_preserved':True,'wait_exemption_seconds':0,'science_credit':0,'scientific_experiment_counter_unchanged':state['budget_used']['executed_research_experiments'],
         'global_ledger_modified':False,'aggregation_rule':'Add each revision aggregation once; prior1.6655555556CPU/.0881075GPU is shown separately so previously imported versions must not be added twice.'}
 path=ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')
 with path.open('x' if seal else 'w',encoding='utf-8') as f:json.dump(result,f,indent=2)
 return result
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--seal',action='store_true');args=parser.parse_args();r=snapshot(args.seal);print(json.dumps({k:v for k,v in r.items() if k!='components'}))
