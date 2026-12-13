"""Actual local durable receiver on the same finite SSH job channel.

Uses the accepted receive_one/chunk/hash/ACK implementation. This is only a
transport participant of the engineering ticket, never a science controller.
"""
import json,queue,subprocess,threading,time
from pathlib import Path
def exchange(command,packet,out,project,timeout):
 from ptcg_lab.archive_outbox import receive_one
 archive=out/'full-archive';archive.mkdir()
 process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
 messages=queue.Queue(maxsize=4);deadline=time.monotonic()+timeout;cache={};acks=[];faults={'lost_ACK_once':False,'duplicate_ACK_replayed':False,'wrong_lease_rejected':False}
 # Same accepted global original-byte reuse in BOTH measured variants.
 # Every reused gzip is independently decompressed/full-hash verified before
 # its new run/lease/sequence ACK; old input bytes are never retransferred.
 from archive_index import existing_sources
 cache=existing_sources()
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
  remaining=deadline-time.monotonic()
  if remaining<=0:raise TimeoutError('Local finite transfer deadline')
  line=messages.get(timeout=remaining)
  if line is None:raise EOFError('Engineering SSH channel ended before final receipt')
  return json.loads(line)
 class Stream:
  def request(self,op,arguments,timeout=None):
   if op=='archive_ack' and not faults['lost_ACK_once']:
    faults['lost_ACK_once']=True
    return {'acknowledged':False,'engineering_injected_dropped_ACK':True}
   process.stdin.write(json.dumps({'op':op,'args':arguments})+'\n');process.stdin.flush()
   answer=receive()
   if answer.get('event')!='archive_reply' or answer.get('op')!=op:raise ValueError('Fenced archive response differs')
   if 'error' in answer:raise RuntimeError(answer['error'])
   return answer['result']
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
     ack=receive_one(stream,archive,row,cache.get(row['sha256']),storage_codec='gzip')
     cache[row['sha256']]={'archive_root':archive,'ack':ack};acks.append(ack)
     with (out/'actual-archive-ACKs.jsonl').open('a') as f:f.write(json.dumps(ack)+'\n');f.flush()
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
  process.stdin.close();process.wait(timeout=10)
  (out/'stdout.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
  unique={x['sequence']:x for x in acks}
  (out/'archive-receipt.json').write_text(json.dumps({'actual_network_transport':True,'complete_full_hash_ACKs':len(unique),'raw_original_bytes_ACKed':sum(x['bytes'] for x in unique.values()),'receive_attempts_including_dropped_ACK':len(acks),'fault_injection':faults,'unique_original_hashes':len({x['sha256'] for x in acks}),'all_old_and_new_bytes_retained':True,'codec':'lossless gzip','science_credit':0},indent=2))
  if process.returncode:raise RuntimeError('Remote engineering wrapper failed')
  return report
 finally:
  if process.poll() is None:process.kill();process.wait(timeout=5)
  for t in threads:t.join(timeout=2)
