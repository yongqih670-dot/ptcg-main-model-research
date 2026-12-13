"""Read-only same-case observer; leaves the frozen observer source untouched."""
import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import observe_job as base
EXTRA=r'''
rows['ticket_GPU_index']=ticket.get('GPU_index');rows['ticket_GPU_uuid']=ticket.get('GPU_uuid');rows['ticket_kind']=ticket['kind']
for name in ('shared-load-latest.json','shared-load-summary.json'):
 path=root/'packet'/name
 if path.exists():
  assert path.stat().st_size<65536
  rows[name]=json.loads(path.read_text())
path=root/'packet/shared-load-trace.jsonl'
if path.exists():rows['shared_raw_trace_bytes_so_far']=path.stat().st_size
'''
base.CODE=base.CODE.replace('print(json.dumps(rows))',EXTRA+'\nprint(json.dumps(rows))')
if __name__=='__main__':base.main()
