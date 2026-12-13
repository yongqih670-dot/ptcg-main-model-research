"""Same accepted bounded reader/sink, one serial terminal GPU case at a time."""
import datetime,json,os,pathlib,time
import psutil
import bounded_cpu_client as accepted
from archive_protocol import plan,complete
from round_scope import ROOT,PROJECT,read,sha,save,protocol_check
from accounting import available

def known_current_originals(folder,protocol):
 from archive_index import existing_sources
 index=existing_sources();allowed={row['sha256'] for row in protocol['source_files'].values()};allowed.add(sha(ROOT/'PERFORMANCE_PROTOCOL.json'))
 inputs=read(ROOT/'INPUT_SOURCES.json')
 for arm in ('A','B'):
  for p in inputs[arm]['index']['points']:
   for ref in [p['model']['object'],p['tail'],*p['references'],*([p['manifest']] if 'manifest' in p else [])]:allowed.add(ref['sha256'])
 current=[]
 for line in (folder/'actual-archive-ACKs.jsonl').read_text().splitlines():
  ack=json.loads(line);allowed.add(ack['sha256']);index[ack['sha256']]={'archive_root':folder/'full-archive','ack':ack};current.append(ack['sha256'])
 result={}
 for digest,source in index.items():
  if digest not in allowed:continue
  if isinstance(source,dict):result[digest]={'kind':'original_full_hash_ACK','source':str(source['archive_root']),'ACK':source['ack'],'bytes':source['ack']['bytes']}
  else:result[digest]={'kind':'exact_retained_original_file','source':str(source),'bytes':source.stat().st_size}
 for name,row in protocol['source_files'].items():result[row['sha256']]={'kind':'exact_retained_original_file','source':str(ROOT/name),'bytes':row['bytes']}
 result[sha(ROOT/'PERFORMANCE_PROTOCOL.json')]={'kind':'exact_retained_original_file','source':str(ROOT/'PERFORMANCE_PROTOCOL.json'),'bytes':(ROOT/'PERFORMANCE_PROTOCOL.json').stat().st_size}
 return result,{'policy':'SAME_FROZEN_PACKET_AND_ORIGINAL_INPUTS_PLUS_THIS_CASE_ACKS_ONLY','allowed_initial_hashes':sorted(result),'current_case_ACK_hashes':sorted(set(current)),'previous_measured_case_output_cache':False}

class CaseArchive(accepted.Phase):
 def __init__(self,index,folder,raw):
  self.protocol=protocol_check();self.start=time.monotonic();self.case=raw['ticket']['case'];self.case_index=index;self.folder=ROOT/'reports'/('case-'+str(index));self.folder.mkdir(exist_ok=True);self.batch=self.folder/'archive-cpu';self.batch.mkdir();(self.batch/'reports').mkdir();(self.batch/'server_readonly.py').write_bytes((ROOT/'server_readonly.py').read_bytes())
  self.id=self.case+'-originals';self.jobs=[];self.sequence=0;self.terminal=True;self.verified=set();self.index,cache=known_current_originals(folder,self.protocol);self.specs=[{'case':self.case,'manifest_sha256':raw['ticket']['manifest_sha256']}]
  self.lock=PROJECT/'research/autonomy/job.lock';self.owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':self.id,'kind':'bounded_CPU_original_archive','science_credit':0};save(self.lock,self.owner);save(self.folder/'CPU_ARCHIVE_START.json',{'source':self.specs,'started_monotonic_ns':time.monotonic_ns(),'whole_seconds_max':1800,'CPU_jobs_max':10,'per_job_seconds_max':600,'cache':cache,'accepted_reader_sink_source_sha256':sha(ROOT/'bounded_cpu_client.py')})
 def remaining(self):return min(1800-(time.monotonic()-self.start),available(active_CPU_seconds=time.monotonic()-self.start)['CPU']-120)
 def rpc(self,request):
  if self.sequence>=10 or sum(1 for p in (ROOT/'reports').glob('case-*/archive-cpu/reports/cpu-job-*/request.json'))>=40:raise ValueError('Fixed per-case/all-round CPU job cap')
  before=accepted.ROOT;accepted.ROOT=self.batch
  try:return super().rpc(request)
  finally:accepted.ROOT=before
 def run(self):
  status='FAILED';primary=None
  try:
   initial=self.rpc({'action':'census'})['inventories'][self.case]['rows'];shards=plan(initial)
   if not 1<=len(shards)<=8:raise ValueError('Case exceeds eight preauthorized bounded shards; no automatic expansion')
   save(self.folder/'FIXED_SHARD_PLAN.json',{'source_case':self.case,'shards':shards,'fixed_CPU_jobs':len(shards)+2,'source_retained':True})
   results=[]
   for shard in shards:
    result=self.rpc({'action':'shard','source':self.specs[0],'shard_id':shard['id'],'request_rows_sha256':shard['sha256'],'rows':shard['rows'],'work_bytes_upper':shard['work_bytes_upper'],'known_hashes':sorted(self.index)})
    results.append(result['shard'])
   final=self.rpc({'action':'census'})['inventories'][self.case]['rows'];proof=complete(initial,final,shards,results);proof.update(source_case=self.case,original_source_manifest_sha256=self.specs[0]['manifest_sha256'],CPU_jobs=len(self.jobs),all_normal_CPU_exits=True)
   used={r['sha256'] for r in proof['files']};save(self.folder/'VERIFIED_ORIGINALS.json',{h:self.index[h] for h in sorted(used)});save(self.folder/'COMPLETE_ORIGINAL_CATALOG.json',proof);status='PASS';return proof
  except BaseException as error:
   primary=error
   try:save(self.folder/'ARCHIVE_FIRST_EXCEPTION.json',{'type':type(error).__name__,'error':str(error),'first_error_preserved':True,'source_case':self.case})
   except BaseException:pass
   raise
  finally:
   try:
    elapsed=time.monotonic()-self.start;save(self.folder/'CPU_ARCHIVE_COST.json',{'aggregation_id':self.id,'kind':'CPU','charged_seconds':elapsed,'status':status,'terminal_proven':self.terminal,'all_CPU_job_times_included_once':True,'science_credit':0})
    if self.terminal:
     if read(self.lock)!=self.owner:raise ValueError('Owned CPU lock changed')
     self.lock.unlink()
    if elapsed>1800:raise TimeoutError('Case original archival whole1800s exceeded; retain original fees')
   except BaseException as cleanup:
    try:save(self.folder/'ARCHIVE_CLEANUP_EXCEPTION.json',{'type':type(cleanup).__name__,'error':str(cleanup),'primary_error_retained':primary is not None,'actual_elapsed_CPU_seconds':time.monotonic()-self.start,'aggregation_id':self.id,'no_fee_reset':True})
    except BaseException:pass
    if primary is None:raise
