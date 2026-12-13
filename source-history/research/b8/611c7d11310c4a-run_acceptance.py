"""Rehash both real immutable B roots in bounded CPU shards; never GPU."""
import datetime,json,os,pathlib,sys,time
from client import ROOT,PROJECT,PARENT,Phase,read,save,sha
from archive_protocol import plan,complete,digest
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(PARENT))
from shared_trace_check import original_bytes

def source(revision,case,index):
 old=ROOT.parent/revision;archive=read(old/'reports/FINAL_ARCHIVE.json');spec=archive['original_cases'][case];raw=read(old/'reports'/('job-'+spec['archive_case'])/'stdout.json');ref=raw['summary']['catalog_reference'];v=read(old/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json')
 for h,p in v.items():
  if h in index and index[h].get('bytes')!=p.get('bytes'):raise ValueError('Conflicting retained source hash size')
  index.setdefault(h,p)
 catalog=json.loads(original_bytes(v[ref['sha256']]))
 if catalog['source_case']!=case:raise ValueError('Real original catalog mismatch')
 return {'case':case,'manifest_sha256':catalog['original_source_manifest_sha256'],'variant':'baseline' if revision.startswith('v8') else 'candidate','original_catalog_sha256':ref['sha256'],'original_revision':str(old)},catalog

def main():
 if read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['status']!='PASS':raise ValueError('New CPU controller/stream negatives required')
 auth=read(ROOT/'AUTHORITY.json')
 if auth['new_GPU_jobs']!=0 or auth['new_B4_authorized'] or auth['CPU_phase_max_seconds']!=3600:raise ValueError('CPU-only direct scope required')
 for name,digest_expected in auth['parent_sealed_sources'].items():
  if sha(PARENT/name)!=digest_expected:raise ValueError('Parent sealed evidence changed')
 index={};sources=[];expected={}
 for revision,case in [('v8_20261108_idle_GPU4','framework-v8-20261108T030742Z-83125c5af8'),('v13_20261108_full_B_lifecycle','framework-v13-20261108T100047Z-3c0908958c')]:
  spec,catalog=source(revision,case,index);sources.append(spec);expected[case]={x['path']:{'sha256':x['sha256'],'bytes':x['bytes']} for x in catalog['files']}
 phase=Phase(index,sources)
 try:
  # One actual local census, included once in the foreground CPU fee.
  import psutil
  start=time.monotonic();logical=0
  census=pathlib.Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
  for directory,dirs,names in os.walk(census,followlinks=False):
   for name in dirs+names:
    q=pathlib.Path(directory)/name
    try:
     if q.is_symlink() or q.is_file():logical+=q.lstat().st_size
    except FileNotFoundError:pass
   phase.local_guard()
  reserve=sum(sum(v['bytes'] for v in expected[s['case']].values()) for s in sources);free=psutil.disk_usage(str(PROJECT)).free
  if logical+reserve>240*2**30 or free-reserve<20*2**30:raise OSError('Actual local all-missing-byte worst reserve cannot fit')
  save(ROOT/'reports/ACTUAL_CAPACITY_ADMISSION.json',{'logical_bytes':logical,'worst_new_exact_copy_bytes':reserve,'physical_free_bytes':free,'projected_GiB':(logical+reserve)/2**30,'local_hard_GiB':240,'physical_free_GiB_min':20,'server_write_bytes':0,'wall_seconds':time.monotonic()-start})
  frozen={p.name:sha(p) for p in ROOT.glob('*.py')};save(ROOT/'CPU_ARCHIVAL_PROTOCOL.json',{'status':'FROZEN_CPU_ONLY_BEFORE_REAL_READS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_hashes':frozen,'source_specs':sources,'authority_sha256':sha(ROOT/'AUTHORITY.json'),'phase_CPU_max_seconds':3600,'CPU_whole_job_max_seconds':600,'original_CPU_whole_job_max_seconds':1800,'per_shard_worst_read_work_bytes':2**30,'read_MiB_per_second_max':4,'single_original_file_bytes_max':128*2**20,'no_server_writes':True,'new_GPU_jobs':0,'no_automatic_retry_or_new_round':True,'science_credit':0})
  initial_result=phase.rpc({'action':'census'});initial=initial_result['inventories'];plans={}
  for spec in sources:
   case=spec['case'];rows=initial[case]['rows']
   if {r['path']:r['bytes'] for r in rows}!={k:v['bytes'] for k,v in expected[case].items()}:raise ValueError('Current real original census differs from sealed catalog')
   plans[case]=plan(rows)
  if sum(len(x) for x in plans.values())+2>20:raise ValueError('Fixed controlled-job cap20 cannot fit both complete sources')
  save(ROOT/'reports/FIXED_SHARD_PLAN.json',{'sources':sources,'plans':plans,'fixed_jobs':sum(len(x) for x in plans.values())+2,'each_CPU_whole_max_seconds':600,'all_predicted_single_jobs_include30pct_and60s_start_close':True,'science_credit':0})
  print(json.dumps({'phase':'CPU_ONLY_REAL_SHARDS_STARTED','fixed_jobs':sum(len(x) for x in plans.values())+2,'sources':[s['case'] for s in sources],'GPU_jobs':0}),flush=True)
  results={s['case']:[] for s in sources};forced=None
  for spec in sources:
   case=spec['case']
   for shard in plans[case]:
    known=set(phase.index)
    if forced is None:
     matches=[r for r in shard['rows'] if 2**20<r['bytes']<=8*2**20]
     if matches:
      chosen=matches[0];h=expected[case][chosen['path']]['sha256'];known.discard(h);forced={'case':case,'path':chosen['path'],'sha256':h,'bytes':chosen['bytes'],'purpose':'Real missing-large-original transport/partial/durable full-SHA path; old bytes retained'};save(ROOT/'reports/REAL_MISSING_BYTE_PATH.json',forced)
    rpc=phase.rpc({'action':'shard','source':spec,'shard_id':shard['id'],'request_rows_sha256':shard['sha256'],'rows':shard['rows'],'work_bytes_upper':shard['work_bytes_upper'],'known_hashes':sorted(known)})
    for row in rpc['shard']['rows']:
     if {'sha256':row['sha256'],'bytes':row['bytes']}!=expected[case][row['path']]:raise ValueError('Fresh full original hash differs from previous sealed original')
    results[case].append(rpc['shard'])
    print(json.dumps({'phase':'REAL_ORIGINAL_SHARD_PASS','variant':spec['variant'],'shard_id':shard['id'],'files':len(rpc['shard']['rows']),'whole_seconds':rpc['whole_seconds'],'maximum_seconds':600,'remaining_phase_seconds':phase.remaining()}),flush=True)
  final_result=phase.rpc({'action':'census'});final=final_result['inventories'];complete_sources={}
  for spec in sources:
   case=spec['case'];proof=complete(initial[case]['rows'],final[case]['rows'],plans[case],results[case]);proof.update(source_case=case,original_source_manifest_sha256=spec['manifest_sha256'],variant=spec['variant'],original_catalog_sha256=spec['original_catalog_sha256']);complete_sources[case]=proof
  if forced is None or not any(j['new_exact_exported_bytes']>=forced['bytes'] for j in phase.jobs):raise ValueError('Actual missing-large-original stream not exercised')
  for name,h in frozen.items():
   if sha(ROOT/name)!=h:raise ValueError('CPU source changed during acceptance')
  used={r['sha256'] for v in complete_sources.values() for r in v['files']};save(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json',{h:phase.index[h] for h in sorted(used)})
  report={'status':'PASS_REAL_BOTH_SOURCE_BOUNDED_CPU_ARCHIVAL','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sources':complete_sources,'controlled_jobs':[{k:v for k,v in j.items() if k not in ['inventories','shard']} for j in phase.jobs],'complete_normal_CPU_exits':True,'actual_maximum_job_seconds':max(j['whole_seconds'] for j in phase.jobs),'all_jobs_within600_and_original1800':True,'all_original_paths_sizes_and_full_hashes_match_previous_sealed_catalogs':True,'all_initial_and_final_inode_censuses_exact':True,'actual_missing_large_original_export_verified':forced,'old_baseline_GPU_failure_not_reclassified':True,'server_files_written':0,'old_results_and_fees_unchanged':True,'new_GPU_jobs':0,'science_credit':0};save(ROOT/'reports/ACTUAL_CPU_ARCHIVAL_ACCEPTANCE.json',report)
  cost=phase.seal('PASS_REAL_BOUNDED_ARCHIVAL_CPU_PHASE');print(json.dumps({'phase':'REAL_CPU_ARCHIVAL_SEALED','status':report['status'],'new_CPU_hours':cost['this_revision_hours']['CPU'],'ordinary_CPU_hours_remaining':cost['ordinary_hours_remaining']['CPU']}),flush=True)
 except BaseException as e:
  save(ROOT/'reports/STOP_LOSS.json',{'status':'CPU_ARCHIVAL_ACCEPTANCE_FAILED_NO_AUTOMATIC_RETRY','type':type(e).__name__,'error':str(e),'all_bytes_fees_and_failures_retained':True,'new_GPU_jobs':0,'no_B4_or_replacement_round':True,'terminal_proven':phase.terminal})
  phase.seal('FAILED_CPU_PHASE_PRESERVE_ALL_ORIGINALS');raise
if __name__=='__main__':main()
