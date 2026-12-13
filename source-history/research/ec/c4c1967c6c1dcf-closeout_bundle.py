"""Lossless full evidence bundle, independent original-byte hashes and ACK."""
import json,os
from pathlib import Path
import runtime as r

def archive_extras(work,backend,outbox,drain,keepalive=None,required_names=None):
 from ptcg_lab.io import atomic_json,sha256
 names=['expected-0.pt','expected-1.pt','expected-state-0.json','expected-state-1.json',
        'cold-0.json','cold-1.json','cold-0.stdout','cold-1.stdout','cold-0.stderr','cold-1.stderr',
        'final-engineering-state.pt','full-update.json','recovery-v2.json','framework-v2-cadence.jsonl',
        'league.json','TR17-selfplay-snapshot-audit.json','TR17-real-input-parity.json',
        'native-replay.json','frozen-batch-schedule.json','ticket.json','reliable-ACK.json',
        'instrumentation-calibration.json','phase-timing-main.json']
 if required_names is not None:
  if not r.TICKET.get('control_preaccept') or r.TICKET.get('kind')!='GPU':raise ValueError('Only explicit partial-only GPU preaccept may use its own phase contract')
  if required_names!=['expected-0.pt', 'expected-1.pt', 'expected-state-0.json', 'expected-state-1.json', 'cold-0.json', 'cold-1.json', 'cold-0.stdout', 'cold-1.stdout', 'cold-0.stderr', 'cold-1.stderr', 'final-engineering-state.pt', 'recovery-v2.json', 'framework-v2-cadence.jsonl', 'league.json', 'TR17-real-input-parity.json', 'native-replay.json', 'frozen-batch-schedule.json', 'ticket.json', 'reliable-ACK.json', 'instrumentation-calibration.json', 'phase-timing-main.json', 'partial-preaccept.json']:raise ValueError('Exact declared partial-preaccept artifacts required')
  names=required_names
 for name in names:
  if not (work/name).is_file():raise FileNotFoundError('Required closeout artifact missing: '+name)
 names=sorted(set(names)|{p.name for p in work.iterdir() if p.is_file() and p.name not in ('capacity.json','writer.lock','extra-evidence-manifest.json')})
 snapshot=work/'closeout-snapshot';snapshot.mkdir();sources={}
 for name in names:
  path=work/name
  if path.suffix!='.pt':
   data=path.read_bytes()
   if len(data)>8*2**20:raise ValueError('Bounded closeout metadata snapshot exceeded')
   target=snapshot/name
   with target.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
   sources[name]=target
  else:sources[name]=path
 files={name:{'bytes':sources[name].stat().st_size,'sha256':sha256(sources[name])} for name in names}
 atomic_json(work/'extra-evidence-manifest.json',{'schema':1,'run_id':work.name,'files':files,'science_credit':0})
 names.append('extra-evidence-manifest.json')
 sources['extra-evidence-manifest.json']=work/'extra-evidence-manifest.json'
 references={}
 for name in names:
  if keepalive is not None:keepalive()
  path=sources[name];size=path.stat().st_size
  if not 0<size<=128*2**20:
   if size==0:continue  # Empty stdout/stderr retained by manifest's exact hash.
   raise ValueError('Original128MiB archive object bound exceeded')
  def write(stream):
   with backend.objects.reader.open(path) as source:
    while data:=source.read(2**20):r.guard(60);stream.write(data)
  ref=backend.objects.put(write,size,'data')
  if ref['sha256']!=sha256(path):raise ValueError('Closeout original byte hash differs')
  references[name]=ref;outbox.queue(ref['path'],ref['sha256'])
 result=drain(outbox,keepalive)
 result.update(original_file_references=references,files=files,lossless_original_bytes=True,empty_files_proven_by_manifest=True)
 return result
