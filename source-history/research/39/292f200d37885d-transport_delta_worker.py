"""Real complete B model/Adam original bytes across actual paired wire codec."""
import hashlib,json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.bind('candidate');r.live();r.guard(120)
from archive_session import EngineeringOutbox,drain
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
work=r.ROOT/r.TICKET['case'];work.mkdir();(work/'objects').mkdir()
spec,source=r.input_source('B');hashes=['3e70966fcbfcaf00a0bfa6f617933e5072be21c173a3963d6d729c4816125419','0b096bc4decf2928a6b6f5829732eb3e0a4827e33e0eff116d0cf0c5d5a22015']
last=0
def guard():
 global last
 if time.monotonic()-last>2:r.guard(60);last=time.monotonic()
reader=ReadEnvelope(4*2**20,stop=guard);refs=[]
for digest in hashes:
 original=source/'objects'/('model-'+digest+'.bin');dest=work/'objects'/original.name
 if original.is_symlink() or original.resolve()!=original or original.stat().st_size!=67072585:raise ValueError('Bound actual original B model/Adam payload missing/changed')
 checksum=hashlib.sha256()
 with reader.open(original) as src,dest.open('xb') as target:
  while data:=src.read(2**20):target.write(data);checksum.update(data)
  target.flush();os.fsync(target.fileno())
 if checksum.hexdigest()!=digest:raise ValueError('Complete actual source state byte hash differs')
 refs.append({'path':dest.relative_to(work).as_posix(),'sha256':digest,'bytes':dest.stat().st_size})
out=EngineeringOutbox(work,optimizations={'outbox_cache':True});out._candidate_queue_index=True;out._candidate_delta_transport=True
for ref in refs:out.queue(ref['path'],ref['sha256'])
result=drain(out);stats=out._delta_transport_stats
if out.pending()['pending_objects'] or stats['delta_chunks']==0 or stats['actual_wire_bytes']>=stats['original_zlib_bytes']:raise ValueError('Actual full-size delta wire/ACK proof incomplete')
r.write_summary({'status':'PASS','actual_complete_original_B_model_Adam_files':refs,'full_original_bytes':sum(x['bytes'] for x in refs),'lossless_wire_delta_stats':stats,'actual_local_full_hash_ACK':result,'original_sources_unchanged':True,'science_credit':0,'original_ACK_schema_and_gzip_storage_unchanged':True})
