import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import observe_job as base
EXTRA=r'''
rows['GPU_index']=ticket['GPU_index'];rows['GPU_uuid']=ticket['GPU_uuid'];rows['kind']=ticket['kind']
path=root/'packet/shared-load-latest.json'
if path.exists():
 assert path.stat().st_size<65536
 rows['live_complete_inventory']=json.loads(path.read_text())
 rows['live_inventory_age_seconds']=time.time()-rows['live_complete_inventory']['observed_unix']
path=root/'packet/shared-load-summary.json'
if path.exists():
 assert path.stat().st_size<65536;rows['completed_inventory_summary']=json.loads(path.read_text())
path=root/'packet/idle-gpu-raw.jsonl.gz'
if path.exists():rows['raw_XML_compressed_bytes_so_far']=path.stat().st_size
'''
base.CODE=base.CODE.replace('print(json.dumps(rows))',EXTRA+'\nprint(json.dumps(rows))')
if __name__=='__main__':base.main()
