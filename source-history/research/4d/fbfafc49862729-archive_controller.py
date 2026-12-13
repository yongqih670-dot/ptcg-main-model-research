"""Actual local durable receiver on the same finite SSH job channel.

Uses the accepted receive_one/chunk/hash/ACK implementation. This is only a
transport participant of the engineering ticket, never a science controller.
"""
import importlib,json,queue,subprocess,sys,threading,time,types
import psutil
from pathlib import Path
def exchange(command,packet,out,project,timeout):
 namespace='_framework_v4_paired_receiver'
 package=types.ModuleType(namespace);package.__path__=[str(Path(__file__).resolve().parent/'candidate/ptcg_lab')];sys.modules[namespace]=package
 receive_one=importlib.import_module(namespace+'.archive_outbox').receive_one
 archive=out/'full-archive';archive.mkdir()
 process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
 local_process=psutil.Process();ssh_process=psutil.Process(process.pid);local_peak=ssh_peak=0
 def sample_local_RSS():
  nonlocal local_peak,ssh_peak
  if psutil.virtual_memory().available<8*2**30:raise MemoryError('Local8GiB host reserve during full archive')
  for proc,label in ((local_process,'local'),(ssh_process,'ssh')):
   try:
    info=proc.memory_info();value=getattr(info,'peak_wset',info.rss)
    if label=='local':local_peak=max(local_peak,value)
    else:ssh_peak=max(ssh_peak,value)
   except psutil.NoSuchProcess:pass
  if local_peak+ssh_peak>2*2**30:raise MemoryError('Local controller2GiB process-tree envelope')
 messages=queue.Queue(maxsize=4);deadline=time.monotonic()+timeout;cache={};acks=[];faults={'lost_ACK_once':False,'duplicate_ACK_replayed':False,'wrong_lease_rejected':False}
 # Same accepted global original-byte reuse in BOTH measured variants.
 # Every reused gzip is independently decompressed/full-hash verified before
 # its new run/lease/sequence ACK; old input bytes are never retransferred.
 from archive_index import existing_sources
 cache={} if packet.get('wire_fixture_no_cache') else existing_sources()
 initial_cache_policy='NO_CACHE_CPU_FIXTURE' if packet.get('wire_fixture_no_cache') else 'GENERAL_ORIGINAL_BYTE_ARCHIVAL'
 if packet['worker']=='checkpoint_watchdog.py':
  # Identical pre-run visibility for both variants and every repetition.
  # Qualification outputs and earlier measured outputs cannot prewarm one
  # variant. Newly received aliases may still reuse bytes within THIS run.
  inputs=json.loads((Path(__file__).resolve().parent/'INPUT_SOURCES.json').read_text(encoding='utf-8-sig'));allowed=set()
  for arm in ('A','B'):
   for point in inputs[arm]['index']['points']:
    for ref in [point['model']['object'],point['tail'],*point['references'],*([point['manifest']] if 'manifest' in point else [])]:allowed.add(ref['sha256'])
  cache={digest:source for digest,source in cache.items() if digest in allowed}
  if packet.get('benchmark_case') is not None:
   protocol=json.loads((Path(__file__).resolve().parent/'PERFORMANCE_PROTOCOL.json').read_text(encoding='utf-8-sig'))
   fixed=set(protocol['initial_archive_cache_by_arm'][packet['arguments'][0]]['hashes'])
   if not fixed<=allowed or not fixed<=cache.keys():raise ValueError('Frozen initial original-input cache bytes missing or outside inputs')
   cache={digest:cache[digest] for digest in sorted(fixed)}
  initial_cache_policy='FROZEN_ORIGINAL_INPUT_GRAPHS_ONLY_NO_PRIOR_OUTPUTS'
 initial_cache_hashes=sorted(cache)
 delta_chunks=0;maximum_base=0;servicing_priority=False;priority_transfers=0
 def record(row,ack):
  cache[row['sha256']]={'archive_root':archive,'ack':ack};acks.append(ack)
  with (out/'actual-archive-ACKs.jsonl').open('a') as f:f.write(json.dumps(ack)+'\n');f.flush()
 def read_stdout():
  try:
   while line:=process.stdout.readline(2*2**20):messages.put(line)
  finally:messages.put(None)
 def read_stderr():
  with (out/'stderr.txt').open('w',encoding='utf-8') as f:
   for line in process.stderr:f.write(line);f.flush()
 threads=[threading.Thread(target=read_stdout,daemon=True),threading.Thread(target=read_stderr,daemon=True)]
 for t in threads:t.start()
 process.stdin.write(json.dumps(packet)+'\n');process.stdin.flush()
 def receive():
  while True:
   sample_local_RSS()
   remaining=deadline-time.monotonic()
   if remaining<=0:raise TimeoutError('Local finite transfer deadline')
   try:line=messages.get(timeout=min(1,remaining));break
   except queue.Empty:continue
  if line is None:raise EOFError('Engineering SSH channel ended before final receipt')
  return json.loads(line)
 class Stream:
  def request(self,op,arguments,timeout=None):
   nonlocal delta_chunks,maximum_base,servicing_priority,priority_transfers
   if op=='archive_ack' and not faults['lost_ACK_once']:
    faults['lost_ACK_once']=True
    return {'acknowledged':False,'engineering_injected_dropped_ACK':True}
   process.stdin.write(json.dumps({'op':op,'args':arguments})+'\n');process.stdin.flush()
   answer=receive()
   if answer.get('event')=='final':
    terminal=answer.get('report',{})
    (out/'terminal-event.json').write_text(json.dumps(answer,indent=2),encoding='utf-8')
    (out/'terminal-report.json').write_text(json.dumps(terminal,indent=2),encoding='utf-8')
    raise RuntimeError('Remote terminal during '+op+': native returncode='+str(terminal.get('returncode'))+'; '+str(terminal.get('stderr',''))[-3000:])
   if answer.get('event')!='archive_reply' or answer.get('op')!=op:raise ValueError('Fenced archive response differs')
   if 'error' in answer:raise RuntimeError(answer['error'])
   result=answer['result']
   if op=='archive_chunk' and not servicing_priority:
    servicing_priority=True
    try:
     for row in answer.get('priority_objects',[])[:4]:
      if row['sequence']==arguments['object_sequence']:continue
      if row['run_id']!=packet['case'] or row['lease_epoch']!=1 or not 0<=row['bytes']<=2**20:raise ValueError('Priority recovery metadata identity/bound differs')
      with (out/'actual-outbox-rows.jsonl').open('a') as f:f.write(json.dumps(row)+'\n');f.flush()
      ack=receive_one(self,archive,row,cache.get(row['sha256']),storage_codec='gzip',base_sources=cache);record(row,ack);priority_transfers+=1
    finally:servicing_priority=False
   if op=='archive_chunk' and result.get('codec') in ('zlib-xor','zlib-xor-shift'):
    delta_chunks+=1;maximum_base=max(maximum_base,result['base_bytes'])
   return result
 stream=Stream();report=None
 try:
  while report is None:
   event=receive()
   if event.get('event')=='archive_begin':
    if event['run_id']!=packet['case'] or event['epoch']!=1:raise ValueError('Engineering archive identity differs')
    while True:
     pending=stream.request('archive_pending',{'limit':1})
     if not pending['objects']:break
     row=pending['objects'][0]
     if row['run_id']!=packet['case'] or row['lease_epoch']!=1:raise ValueError('Outbox row identity differs')
     with (out/'actual-outbox-rows.jsonl').open('a') as f:f.write(json.dumps(row)+'\n');f.flush()
     ack=receive_one(stream,archive,row,cache.get(row['sha256']),storage_codec='gzip',base_sources=cache)
     record(row,ack)
     if len(acks)>1 and not faults['duplicate_ACK_replayed']:
      reply=stream.request('archive_ack',{'ack':ack})
      if reply.get('replayed') is not True:raise ValueError('Repeated durable ACK was not idempotent')
      faults['duplicate_ACK_replayed']=True
      try:stream.request('archive_ack',{'ack':dict(ack,lease_epoch=2)})
      except RuntimeError:faults['wrong_lease_rejected']=True
      else:raise ValueError('Foreign lease ACK accepted')
    stream.request('archive_done',{})
   elif event.get('event')=='final':report=event['report']
   else:raise ValueError('Unknown finite engineering wire event: '+str(event)[:300])
  sample_local_RSS();process.stdin.close();process.wait(timeout=10)
  report['local_controller_process_RSS_upper_bound_bytes']=local_peak+ssh_peak
  report['local_RSS_metric']='Sum of individual OS process peak working sets; noncoincident peaks make this conservative.'
  (out/'stdout.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
  unique={x['sequence']:x for x in acks}
  (out/'archive-receipt.json').write_text(json.dumps({'actual_network_transport':True,'initial_cache_policy':initial_cache_policy,'initial_cache_hashes':initial_cache_hashes,'complete_full_hash_ACKs':len(unique),'raw_original_bytes_ACKed':sum(x['bytes'] for x in unique.values()),'receive_attempts_including_dropped_ACK':len(acks),'fault_injection':faults,'unique_original_hashes':len({x['sha256'] for x in acks}),'all_old_and_new_bytes_retained':True,'codec':'lossless gzip','wire_delta_chunks_reconstructed':delta_chunks,'maximum_transient_verified_base_bytes':maximum_base,'small_recovery_metadata_preemptions':priority_transfers,'science_credit':0},indent=2))
  if process.returncode:raise RuntimeError('Remote engineering wrapper failed')
  return report
 finally:
  if process.poll() is None:process.kill();process.wait(timeout=5)
  for t in threads:t.join(timeout=2)
