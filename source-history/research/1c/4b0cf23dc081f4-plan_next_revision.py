"""Fresh read-only bounded planning after closure; never authorizes any cap."""
import datetime,json,math,os,shlex,subprocess,sys,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
sys.path.insert(0,str(ROOT))
from performance import read,save_new,sha
from accounting import availability
CODE=r'''
import json,os,pathlib,resource,shutil,signal,time
signal.alarm(180);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
roots=[pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3'),pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')];sizes=[]
for root in roots:
 assert root.resolve()==root and root.stat().st_uid==os.getuid()
 assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
 total=0
 for current,dirs,names in os.walk(root,followlinks=False):
  for name in dirs+names:
   p=pathlib.Path(current)/name
   try:
    if p.is_symlink() or p.is_file():total+=p.lstat().st_size
   except FileNotFoundError:pass
 sizes.append(total)
print(json.dumps({'owned_roots':[str(x) for x in roots],'logical_bytes':sizes,'total_logical_bytes':sum(sizes),'physical_free_bytes':shutil.disk_usage(roots[0]).free,'server_files_written':0,'at_unix':time.time()}))
'''
def main():
 if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Fresh closure planning requires no active owned job')
 if (ROOT/'reports/FINAL_COST_LEDGER.json').exists():raise RuntimeError('Plan before final fee seal')
 if psutil.virtual_memory().available<8*2**30:raise MemoryError('Keep original local8GiB reserve')
 if not read(ROOT/'reports/FINAL_ARCHIVE.json')['server_case_census_exactly_covered']:raise ValueError('Complete originals first')
 started=time.monotonic()
 try:
  logical=0
  census=Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
  for current,dirs,names in os.walk(census,followlinks=False):
   for name in dirs+names:
    p=Path(current)/name
    try:
     if p.is_symlink() or p.is_file():logical+=p.lstat().st_size
    except FileNotFoundError:pass
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
  result=subprocess.run(command,capture_output=True,text=True,timeout=190,check=True);server=json.loads(result.stdout)
  eligibility=read(ROOT/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json')
  if not eligibility['passed']:raise ValueError('Historical A correctness/reuse failed; diagnose before proposing another measurement')
  protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json')
  b_retention=math.ceil(1.3*4*protocol['qualification']['B']['retained_bytes'])
  growth=b_retention+2**30
  capacity_needed=math.ceil((server['total_logical_bytes']+growth)/2**30)
  proposed_server=max(240,16*math.ceil(capacity_needed/16))
  remaining=availability(planning_api_version=4);remaining['GPU']-=read(ROOT/'reports/SUPPLEMENTAL_GPU_EXIT_COST.json')['charged_seconds']/3600
  alternative_growth=protocol['forecast_server_new_retained_bytes']+2**30
  alternative_needed=math.ceil((server['total_logical_bytes']+alternative_growth)/2**30)
  value={'status':'UNAUTHORIZED_NEXT_REVISION_PROPOSAL_ONLY','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
         'current_invalid_protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'old_exactly_eight135minute_scope_not_reused':True,
         'server_observation':server,'local_logical_bytes':logical,'local_free_bytes':psutil.disk_usage(str(PROJECT)).free,'local_available_RAM_bytes':psutil.virtual_memory().available,
         'recommended_new_measurement_count':4,'recommended_reused_historical_A_measurements':4,
         'historical_A_reuse_eligibility_sha256':sha(ROOT/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json'),
         'new_four_B_retention_forecast_plus_closure_bytes':growth,'server_forecast_required_GiB':capacity_needed,
         'proposed_new_scope_server_hard_GiB':proposed_server,'proposed_new_scope_server_warning_GiB':200 if proposed_server==240 else proposed_server-32,
         'local_hard_GiB_unchanged':240,'local_warning_GiB_unchanged':200,'physical_free_GiB_unchanged':20,
         'local_fits_original_hard_and_free':logical+growth<=240*2**30 and psutil.disk_usage(str(PROJECT)).free-growth>=20*2**30,
         'server_physical_free_fits_new_forecast':server['physical_free_bytes']-growth>=20*2**30,
         'ordinary_hours_remaining_before_final_audit':remaining,
         'maximum_new_four_B_GPU_hours':9,'prospective_CPU_closure_upper_hours':(4*1950+2*1800+1800)/3600,
         'full_new_eight_alternative':{'maximum_GPU_hours':18,'CPU_closure_upper_hours':(8*1950+2*1800+1800)/3600,'retention_forecast_plus_closure_bytes':alternative_growth,'server_forecast_required_GiB':alternative_needed,'server_hard_GiB':max(240,16*math.ceil(alternative_needed/16)),'local_fits_240GiB':logical+alternative_growth<=240*2**30,'server_physical_free_fits':server['physical_free_bytes']-alternative_growth>=20*2**30},
         'cumulative_budgets_and_final_reserves_not_expanded':True,
         'original_science_and_frozen_performance_thresholds_unchanged':True,
         'requested_scope':'One explicitly NEW protocol may reuse ALL four historical A observations after passing-path/cold/full-model/Adam/RNG/workload/environment proof, and predeclare exactly four NEW B measurements baseline/candidate/candidate/baseline,135minutes whole case each. Old V4 eight-case protocol remains INVALID; original B failure/costs retained. Disclose A before repair and B after repair. No science; cumulative quotas/final reserves retained.',
         'draft_review_sha256':sha(ROOT/'reports/next-revision-draft/DRAFT_REVIEW.json'),
         'actual_CPU_cleanup_acceptance_sha256':sha(ROOT/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json'),
         'additional_implementation_before_any_GPU':['Bind actual explicit new-protocol authority, reused A receipts, successful-path certificate and exactly four new B registrations; no old protocol restart','Freeze complete new source/protocol and original strict gates; memory admission11GiB/runtime8GiB','Reuse unchanged actual A/B numerical/native/Adam/PPO proofs; rerun necessary differences only; no engineering clone adopted scientifically'],
         'science_credit':0,'no_new_authority_activated':True}
  save_new(ROOT/'reports/NEXT_REVISION_CONCRETE_PROPOSAL.json',value)
  print(json.dumps({k:v for k,v in value.items() if k not in ['server_observation','additional_implementation_before_any_GPU']}))
 finally:
  save_new(ROOT/'reports/preparation-next-revision-fresh-plan.json',{'aggregation_id':'framework-v4-next-revision-fresh-plan','kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual local/server owned logical capacity and original ordinary budget planning; read only, no new authority activated.','science_credit':0})
if __name__=='__main__':main()
