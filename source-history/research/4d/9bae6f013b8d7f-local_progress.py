"""Small foreground observation of existing local receipts; no SSH or worker."""
import datetime,json,sys,time,uuid
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def rows(path):
 if not path.exists():return []
 if path.stat().st_size>16*2**20:raise ValueError('Bounded local progress file exceeded')
 result=[]
 for line in path.read_text(encoding='utf-8').splitlines():
  try:result.append(json.loads(line))
  except json.JSONDecodeError:break  # A concurrently appended last line can be incomplete.
 return result
def main():
 started=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
 try:
  lock=PROJECT/'research/autonomy/job.lock';value={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'local_available_GiB':psutil.virtual_memory().available/2**30,'network_calls':0,'science_credit':0}
  if lock.exists():
   owner=json.loads(lock.read_text(encoding='utf-8'));process=psutil.Process(owner['pid'])
   if process.create_time()!=owner['created']:raise ValueError('Local owned launcher identity differs')
   case=owner['case'];folder=ROOT/'reports'/('job-'+case);request=folder/'REQUEST.json'
   ack=rows(folder/'actual-archive-ACKs.jsonl');outbox=rows(folder/'actual-outbox-rows.jsonl');unique={x['sequence']:x for x in ack}
   value.update(case=case,owned_local_launcher_alive=process.is_running(),locally_full_hash_ACK_objects=len(unique),original_MiB_full_hash_ACKed=sum(x['bytes'] for x in unique.values())/2**20)
   if request.exists():
    packet=json.loads(request.read_text(encoding='utf-8'));value.update(kind=packet['kind'],arguments=packet['arguments'],benchmark_index=packet.get('benchmark_case'))
   if outbox:value['current_archive_object']={k:outbox[-1][k] for k in ('sequence','object','bytes')}
   if ack:value['last_local_ACK_at']=datetime.datetime.fromtimestamp((folder/'actual-archive-ACKs.jsonl').stat().st_mtime,datetime.timezone.utc).isoformat()
   path=folder/'stderr.txt'
   if path.exists():value['primary_channel_stderr_tail']=path.read_text(encoding='utf-8')[-2000:]
   sealed=[x for x in unique.values() if x['object'].startswith('objects/manifest-') and x['bytes']<=2**20]
   if sealed:
    sys.path.insert(0,str(PROJECT));from ptcg_lab.archive_compressed import verify_archive
    data=json.loads(verify_archive(folder/'full-archive',sealed[-1],collect=True))
    value['latest_received_manifest_scalars']={k:v for k,v in data.items() if isinstance(v,(int,float,str,bool))}
    if isinstance(data.get('point'),dict):
     point=data['point'];value['latest_received_point']={k:v for k,v in point.items() if isinstance(v,(int,float,str,bool))}
     value['latest_received_point']['model_revision']=point['model']['state_revision']
     refs=[point['model']['object'],point['tail'],*point['references']]
     acked={(x['object'],x['sha256'],x['bytes']) for x in unique.values()}
     missing=[ref['path'] for ref in refs if (ref['path'],ref['sha256'],ref['bytes']) not in acked]
     value['latest_received_point']['full_graph_locally_hash_verified']=not missing
     value['latest_received_point']['references_waiting_ACK']=len(missing)
  else:value['owned_job_lock_present']=False
  journals=[* (ROOT/'reports').glob('DATA_WIRE_FORWARD_PROGRESS-*.json'),* (ROOT/'reports').glob('B_REPAIR_FORWARD_PROGRESS-*.json'),* (ROOT/'reports').glob('VERIFIED_FRAMEWORK_PROGRESS-*.json')]
  progress=max(journals,key=lambda p:p.stat().st_mtime) if journals else None
  if progress is not None:
   try:value['finite_executor']=json.loads(progress.read_text(encoding='utf-8'))['phase']
   except json.JSONDecodeError:pass
  value['frozen_measurements_registered']=len(list((ROOT/'reports').glob('benchmark-registration-*.json')))
  (ROOT/'reports'/('local-observation-'+stamp+'.json')).write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value))
 finally:
  with (ROOT/'reports'/('preparation-localobservation-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump({'aggregation_id':'framework-v4-local-observation-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual bounded foreground local receipt observation; no new network connection, process worker or wait exemption.','science_credit':0},f,indent=2)
if __name__=='__main__':main()
