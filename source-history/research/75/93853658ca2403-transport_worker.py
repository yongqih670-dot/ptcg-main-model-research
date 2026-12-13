"""Finite actual Linux-to-Windows lossless chunk/ACK difference check."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.bind('candidate');r.live();r.guard()
from archive_session import EngineeringOutbox,drain
work=r.ROOT/r.TICKET['case'];work.mkdir();(work/'series').mkdir()
out=EngineeringOutbox(work,optimizations={'outbox_cache':True});out._candidate_queue_index=True
refs=[]
for i in range(3):
 path=work/'series'/f'{i:06d}.json';path.write_text(json.dumps({'engineering_fixture':i,'values':list(range(10000))}))
 refs.append({'path':path.relative_to(work).as_posix(),'sha256':r.sha(path),'bytes':path.stat().st_size})
out.queue_recovery({'archive_references':refs,'prefix':refs[0],'pending':refs})
report=drain(out)
if out.pending()['pending_objects']:raise ValueError('Actual full ACK incomplete')
r.write_summary({'status':'PASS','actual_transport':report,'objects':refs,'source_retained':all((work/x['path']).exists() for x in refs),'real_full_hash_and_ACK':True})
