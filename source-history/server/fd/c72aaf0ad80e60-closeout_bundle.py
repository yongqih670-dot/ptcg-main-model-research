"""Lossless full evidence bundle, independent original-byte hashes and ACK."""
import json,os,tarfile
from pathlib import Path
import runtime as r

def archive_extras(work,backend,outbox,drain):
 from ptcg_lab.io import atomic_json,sha256
 names=['expected-0.pt','expected-1.pt','expected-state-0.json','expected-state-1.json',
        'cold-0.json','cold-1.json','cold-0.stdout','cold-1.stdout','cold-0.stderr','cold-1.stderr',
        'final-engineering-state.pt','full-update.json','recovery-v2.json','framework-v2-cadence.jsonl',
        'league.json','TR17-selfplay-snapshot-audit.json','TR17-real-input-parity.json',
        'native-replay.json','frozen-batch-schedule.json','ticket.json','reliable-ACK.json']
 files={name:{'bytes':(work/name).stat().st_size,'sha256':sha256(work/name)} for name in names}
 atomic_json(work/'extra-evidence-manifest.json',{'schema':1,'run_id':work.name,'files':files,'science_credit':0})
 names.append('extra-evidence-manifest.json')
 maximum=sum((work/name).stat().st_size for name in names)+len(names)*10240+10240
 def write(stream):
  with tarfile.open(fileobj=stream,mode='w|') as archive:
   for name in names:
    r.guard(60);archive.add(work/name,arcname=name,recursive=False)
 ref=backend.objects.put(write,maximum,'data')
 outbox.queue(ref['path'],ref['sha256']);result=drain(outbox)
 result.update(bundle=ref,files=files,lossless_tar_original_bytes=True)
 return result
