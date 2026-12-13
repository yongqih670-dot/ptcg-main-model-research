"""Proposed remaining fourteen CPU shards plus final census, needs approval."""
import datetime,json,pathlib,sys,time
from client import ROOT,PROJECT,PARENT,COST_PARENT,Phase,read,save,sha
from archive_protocol import plan,complete
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(PARENT))
from shared_trace_check import original_bytes

def main():
 auth=read(ROOT/'AUTHORITY.json')
 required={'status':'CONFIRMED_BY_PRIMARY_HUMAN','scope':'V14-remaining-CPU-shards-only-after-stop','source_kind':'primary_user_message_or_reply','CPU_phase_max_seconds':2700,'GPU_jobs_max':0,'CPU_controlled_jobs_max':15,'attempts_max':1,'no_B4':True,'no_scientific_training':True,'old_failed_CPU_seconds_retained':507.29699999999866}
 if any(auth.get(k)!=v for k,v in required.items()) or not auth.get('direct_user_text') or not auth.get('source_event'):raise PermissionError('Direct authority after stopped CPU acceptance required; no automatic continuation')
 if sha(COST_PARENT/'reports/FINAL_COST_LEDGER.json')!=auth['parent_cost_sha256'] or sha(COST_PARENT/'reports/cpu-job-000/result.json')!=auth['passed_census_sha256']:raise ValueError('Parent exact costs/census changed')
 if read(ROOT/'LOCAL_CONTROL_CHAIN_ACCEPTANCE.json')['status']!='PASS_FORWARD_LOCAL_CONTROL_CHAIN_DIFFERENCE_CHECKS':raise ValueError('Forward CPU control checks absent')
 if read(ROOT/'LOCAL_CONTROL_CHAIN_ACCEPTANCE.json')['draft_client_sha256']!=sha(ROOT/'client.py'):raise ValueError('Accepted CPU client changed')
 if read(COST_PARENT/'reports/PHASE_COST_RECEIPT.json')['charged_seconds']+2700>3600:raise ValueError('Do not expand original grouped CPU1h')
 prior=read(COST_PARENT/'reports/cpu-job-000/result.json')
 if prior['status']!='PASS' or prior['native_exitcode']!=0 or not prior['terminal_proven']:raise ValueError('Only original genuine successful census may be reused')
 index={};expected={};specs=[]
 for revision,case,variant in [('v8_20261108_idle_GPU4','framework-v8-20261108T030742Z-83125c5af8','baseline'),('v13_20261108_full_B_lifecycle','framework-v13-20261108T100047Z-3c0908958c','candidate')]:
  old=ROOT.parent/revision;v=read(old/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json');index.update(v);source=read(old/'reports/FINAL_ARCHIVE.json')['original_cases'][case];ref=read(old/'reports'/('job-'+source['archive_case'])/'stdout.json')['summary']['catalog_reference'];catalog=json.loads(original_bytes(v[ref['sha256']]))
  expected[case]={x['path']:{'sha256':x['sha256'],'bytes':x['bytes']} for x in catalog['files']};specs.append({'case':case,'manifest_sha256':catalog['original_source_manifest_sha256'],'variant':variant})
 # The passed census is reused exactly; every shard checks every original
 # inode before/after a fresh full hash, and the final census catches new files.
 initial=prior['inventories'];plans={s['case']:plan(initial[s['case']]['rows']) for s in specs}
 if sum(len(v) for v in plans.values())!=14:raise ValueError('Fourteen exact remaining shards only')
 phase=Phase(index,specs)
 try:
  frozen={p.name:sha(p) for p in ROOT.glob('*.py')};save(ROOT/'CPU_ARCHIVAL_PROTOCOL.json',{'status':'FROZEN_REMAINING_CPU_ONLY','source_hashes':frozen,'authority_sha256':sha(ROOT/'AUTHORITY.json'),'passed_census_sha256':auth['passed_census_sha256'],'source_specs':specs,'fixed_shards':plans,'fixed_CPU_jobs':15,'CPU_whole_job_max_seconds':600,'original_CPU_whole_job_max_seconds':1800,'CPU_phase_max_seconds':2700,'original_failed_and_continuation_combined_CPU_max_seconds':3600,'reuse_actual_local_capacity_admission_sha256':sha(COST_PARENT/'reports/ACTUAL_CAPACITY_ADMISSION.json'),'capacity_proof_rule':'Previous actual local census reserved6.13GB, still retained; this CPU-only scope makes no server writes and only streams exact missing originals into that reserved local growth. Physical free and RAM checked continuously.','no_GPU_or_B4':True,'science_credit':0})
  results={s['case']:[] for s in specs};forced=None
  for spec in specs:
   case=spec['case']
   for shard in plans[case]:
    known=set(phase.index)
    if forced is None:
     candidates=[r for r in shard['rows'] if 2**20<r['bytes']<=8*2**20]
     if candidates:
      row=candidates[0];h=expected[case][row['path']]['sha256'];known.discard(h);forced={'case':case,'path':row['path'],'sha256':h,'bytes':row['bytes']}
    rpc=phase.rpc({'action':'shard','source':spec,'shard_id':shard['id'],'request_rows_sha256':shard['sha256'],'rows':shard['rows'],'work_bytes_upper':shard['work_bytes_upper'],'known_hashes':sorted(known)})
    for row in rpc['shard']['rows']:
     if {'sha256':row['sha256'],'bytes':row['bytes']}!=expected[case][row['path']]:raise ValueError('Actual original full SHA differs from sealed source')
    results[case].append(rpc['shard']);print(json.dumps({'phase':'REAL_REMAINING_SHARD_PASS','variant':spec['variant'],'shard_id':shard['id'],'whole_seconds':rpc['whole_seconds'],'remaining_scope_seconds':phase.remaining()}),flush=True)
  last=phase.rpc({'action':'census'});complete_sources={}
  for spec in specs:
   case=spec['case'];proof=complete(initial[case]['rows'],last['inventories'][case]['rows'],plans[case],results[case]);proof.update(source_case=case,original_source_manifest_sha256=spec['manifest_sha256'],variant=spec['variant']);complete_sources[case]=proof
  if forced is None or not any(j['new_exact_exported_bytes']>=forced['bytes'] for j in phase.jobs):raise ValueError('Real missing-byte path not exercised')
  for name,h in frozen.items():
   if sha(ROOT/name)!=h:raise ValueError('Frozen forward CPU source changed')
  used={row['sha256'] for source in complete_sources.values() for row in source['files']};save(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json',{h:phase.index[h] for h in sorted(used)})
  report={'status':'PASS_REAL_BOTH_SOURCE_BOUNDED_CPU_ARCHIVAL','sources':complete_sources,'controlled_jobs':[{k:v for k,v in j.items() if k not in ['inventories','shard']} for j in phase.jobs],'actual_maximum_job_seconds':max(j['whole_seconds'] for j in phase.jobs),'all_initial_final_censuses_and_full_server_local_original_SHA_exact':True,'all_jobs_under600_and_original1800':True,'old_failed507_297_CPU_seconds_and_all_originals_retained':True,'actual_missing_original_export':forced,'new_GPU_jobs':0,'server_files_written':0,'science_credit':0};save(ROOT/'reports/ACTUAL_CPU_ARCHIVAL_ACCEPTANCE.json',report)
  cost=phase.seal('PASS_REMAINING_CPU_ARCHIVAL');print(json.dumps({'phase':'CPU_REMAINING_WORK_SEALED','CPU_hours':cost['this_revision_hours']['CPU'],'ordinary_CPU_hours_remaining':cost['ordinary_hours_remaining']['CPU'],'GPU_jobs':0}),flush=True)
 except BaseException as error:
  save(ROOT/'reports/STOP_LOSS.json',{'status':'STOP_REMAINING_CPU_ACCEPTANCE_NO_RETRY','type':type(error).__name__,'error':str(error),'no_GPU_or_B4_or_new_round':True,'terminal_proven':phase.terminal});phase.seal('FAILED_REMAINING_CPU_ACCEPTANCE');raise
if __name__=='__main__':main()
