"""Read-only same-case observer; leaves the frozen observer source untouched."""
import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import observe_job as base
EXTRA=r'''
rows['ticket_GPU_index']=ticket.get('GPU_index');rows['ticket_GPU_uuid']=ticket.get('GPU_uuid');rows['ticket_kind']=ticket['kind']
for name in ('shared-load-trace.jsonl','shared-load-raw.jsonl'):
 tail=root/'packet'/name
 if tail.exists():
  with tail.open('rb') as handle:
   handle.seek(max(0,tail.stat().st_size-16000));rows[name+'_tail']=handle.read().decode(errors='replace').splitlines()[-20:]
for name in ('shared-load-latest.json','shared-load-summary.json'):
 path=root/'packet'/name
 if path.exists():
  assert path.stat().st_size<65536
  rows[name]=json.loads(path.read_text())
path=root/'packet/shared-load-trace.jsonl'
if path.exists():
 rows['shared_raw_trace_bytes_so_far']=path.stat().st_size
 samples=0;fallbacks=0;unknown=0
 assert path.stat().st_size<=8*2**20
 with path.open() as stream:
  for line in stream:
   try:entry=json.loads(line)
   except ValueError:
    if not line.endswith('\n'):continue
    raise
   samples+=1;fallbacks+=bool(entry.get('fallback'));unknown+=not entry['supported']
 rows.update(shared_samples_so_far=samples,shared_fallbacks_so_far=fallbacks,shared_unknown_so_far=unknown)
'''
base.CODE=base.CODE.replace('print(json.dumps(rows))',EXTRA+'\nprint(json.dumps(rows))')
if __name__=='__main__':base.main()
