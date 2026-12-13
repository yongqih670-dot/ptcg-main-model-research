"""Real CPU-only shifted original-byte transport, including canonical alias."""
import argparse,hashlib,json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
p=argparse.ArgumentParser();p.add_argument('source_case');a=p.parse_args()
r.bind('candidate');r.live();r.guard(180)
if r.TICKET['kind']!='CPU' or not a.source_case.startswith('framework-v4-') or '/' in a.source_case or '\\' in a.source_case:raise ValueError('Owned terminal CPU fixture only')
from ptcg_lab.fo_v2.durable import identity,safe
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
from archive_session import EngineeringOutbox,drain
source=r.PROJECT/'engineering'/a.source_case
if source.is_symlink() or source.resolve()!=source or source.stat().st_uid!=os.getuid():raise ValueError('Source ownership differs')
ticket=json.loads((source/'ticket.json').read_text());result=json.loads((source/'result.json').read_text())
if ticket['case']!=a.source_case or ticket['project_id']!=r.TICKET['project_id'] or ticket['science_credit']!=0 or result['terminal']['MainPID']!='0':raise ValueError('Complete terminal source proof required')
old=source/'packet'/a.source_case;index=json.loads((old/'recovery-v2.json').read_text());manifest=json.loads((old/'extra-evidence-manifest.json').read_text());league=json.loads((old/'league.json').read_text())['snapshots']
model=index['points'][-1]['model']['object'];prior,latest=league[-2:];expected=manifest['files']['expected-0.pt']
work=r.ROOT/r.TICKET['case'];work.mkdir();refs=[];originals=[];last=0
def guard():
 global last
 if time.monotonic()-last>2:r.guard(60);last=time.monotonic()
reader=ReadEnvelope(4*2**20,stop=guard)
def copy(name,ref,target=None):
 safe(old,name);path=old/name;before=identity(path)
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Original path ownership differs')
 dest=work/(target or 'objects/data-'+ref['sha256']+'.bin');dest.parent.mkdir(parents=True,exist_ok=True);h=hashlib.sha256();n=0
 with reader.open(path) as src,dest.open('xb') as dst:
  while block:=src.read(2**20):dst.write(block);h.update(block);n+=len(block)
  dst.flush();os.fsync(dst.fileno())
 if identity(path)!=before or h.hexdigest()!=ref['sha256'] or n!=ref['bytes']:raise ValueError('Complete independent original SHA differs')
 originals.append((path,before));refs.append({'path':dest.relative_to(work).as_posix(),'sha256':ref['sha256'],'bytes':n})
copy(model['path'],model,'objects/model-'+model['sha256']+'.bin')
prior_ref={'sha256':prior['sha256'],'bytes':(old/prior['path']).stat().st_size}
copy(prior['path'],prior_ref,prior['path'])
copy(prior['path'],prior_ref)
copy(latest['path'],{'sha256':latest['sha256'],'bytes':(old/latest['path']).stat().st_size})
copy('expected-0.pt',expected)
out=EngineeringOutbox(work,optimizations={'outbox_cache':True});out._candidate_queue_index=True;out._candidate_delta_transport=True
for ref in refs:out.queue(ref['path'],ref['sha256'])
receipt=drain(out);stats=out._delta_transport_stats
if out.pending()['pending_objects'] or stats.get('shifted_data_chunks',0)==0 or stats['actual_wire_bytes']>=stats['original_zlib_bytes']:raise ValueError('Actual shifted full data/ACK byte saving absent')
for path,before in originals:
 if identity(path)!=before:raise ValueError('Original source changed')
r.write_summary({'status':'PASS','source_case':a.source_case,'original_files':refs,'all_original_SHA_exact_and_ACKed':True,'canonical_then_sealed_alias_exercised':True,'lossless_wire_delta_stats':stats,'actual_network_ACK':receipt,'no_cross_case_receiver_cache':True,'all_original_sources_unchanged':True,'positive_optimizer_steps':0,'science_credit':0})
