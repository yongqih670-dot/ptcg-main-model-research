"""Actual no-cache CPU wire: earlier/final ACKed models and matching data."""
import hashlib,json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.bind('candidate');r.live();r.guard(180)
if r.TICKET['kind']!='CPU':raise ValueError('Zero-update CPU transport only')
from ptcg_lab.fo_v2.durable import identity,safe
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
from archive_session import EngineeringOutbox,drain
case='framework-v4-20261106T205135Z-615d0cac82';source=r.PROJECT/'engineering'/case
if source.is_symlink() or source.resolve()!=source or source.stat().st_uid!=os.getuid():raise ValueError('Closed source ownership differs')
ticket=json.loads((source/'ticket.json').read_text());result=json.loads((source/'result.json').read_text())
if ticket['case']!=case or ticket['science_credit']!=0 or ticket['project_id']!=r.TICKET['project_id'] or result['terminal']['MainPID']!='0':raise ValueError('Original terminal source binding differs')
old=source/'packet'/case;early=json.loads((old/'cold-source-point-1.json').read_text())['model']['object'];latest=json.loads((old/'recovery-v2.json').read_text())['points'][-1]['model']['object'];manifest=json.loads((old/'extra-evidence-manifest.json').read_text())
if early['sha256']==latest['sha256'] or manifest['run_id']!=case:raise ValueError('Two distinct genuine earlier/final models required')
work=r.ROOT/r.TICKET['case'];work.mkdir();refs=[];originals=[];last=0
def guard():
 global last
 if time.monotonic()-last>2:r.guard(60);last=time.monotonic()
reader=ReadEnvelope(4*2**20,stop=guard)
def copy(name,ref,kind):
 safe(old,name);path=old/name;before=identity(path)
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid() or not 16*2**20<=ref['bytes']<=128*2**20:raise ValueError('Private bounded complete original required')
 dest=work/'objects'/(kind+'-'+ref['sha256']+'.bin');dest.parent.mkdir(exist_ok=True);h=hashlib.sha256();n=0
 with reader.open(path) as src,dest.open('xb') as dst:
  while data:=src.read(2**20):dst.write(data);h.update(data);n+=len(data)
  dst.flush();os.fsync(dst.fileno())
 if identity(path)!=before or h.hexdigest()!=ref['sha256'] or n!=ref['bytes']:raise ValueError('Complete original source SHA differs')
 originals.append((path,before));refs.append({'path':dest.relative_to(work).as_posix(),'sha256':ref['sha256'],'bytes':n})
copy(early['path'],early,'model');copy(latest['path'],latest,'model')
for name in ('expected-0.pt','final-engineering-state.pt'):copy(name,manifest['files'][name],'data')
out=EngineeringOutbox(work,optimizations={'outbox_cache':True});out._candidate_queue_index=True;out._candidate_delta_transport=True
for ref in refs:out.queue(ref['path'],ref['sha256'])
receipt=drain(out)
if out.pending()['pending_objects']:raise ValueError('Incomplete actual original-byte ACK')
plans=out._shift_base_plans
if plans[2]['sha256']!=early['sha256'] or plans[3]['sha256']!=latest['sha256']:raise ValueError('Actual opaque probes failed earlier/final matching-model discrimination')
for path,before in originals:
 if identity(path)!=before:raise ValueError('Original source modified')
r.write_summary({'status':'PASS','actual_original_files':refs,'all_original_SHA_exact_and_full_ACKed':True,'actual_same_lease_base_sequences':{'early_warm_data':plans[2]['sequence'],'final_data':plans[3]['sequence']},'expected_earlier_model_and_final_model_selected':True,'lossless_wire_delta_stats':out._delta_transport_stats,'probe_scores':getattr(out,'_shift_base_probe_scores',{}),'actual_network_ACK':receipt,'no_cross_case_initial_cache':True,'original_sources_unchanged':True,'science_credit':0,'positive_optimizer_steps':0})
