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

from serial_case_archive import CaseArchive
