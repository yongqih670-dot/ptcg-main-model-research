"""Materialize only two small real retained originals, not the2.41GiB archive."""
import gzip,hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parent;OLD=ROOT.parent/'v23_20261109_local_repair_continuation'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def raw(archive,ack):
 target=Path('\\\\?\\'+str((archive/ack['archive_relative']).resolve())) if os.name=='nt' else archive/ack['archive_relative']
 wire=target.read_bytes();assert len(wire)==ack['storage']['bytes'] and hashlib.sha256(wire).hexdigest()==ack['storage']['sha256']
 data=gzip.decompress(wire);assert len(data)==ack['bytes']<=4*2**20 and hashlib.sha256(data).hexdigest()==ack['sha256'];return data
job=OLD/'reports/job-framework-v23-20261109T032620Z-789fae3ffc';acks=[json.loads(s) for s in (job/'actual-archive-ACKs.jsonl').read_text(encoding='utf-8').splitlines()];idx={x['sha256']:x for x in acks};m=next(x for x in reversed(acks) if '/manifest-' in x['object']);manifest=raw(job/'full-archive',m);view=json.loads(manifest);ref=view['point']['tail'];a=idx[ref['sha256']];assert a['object']==ref['path'] and a['bytes']==ref['bytes'];data=raw(job/'full-archive',a)
folder=ROOT/'reports/real-inputs';folder.mkdir()
for name,value in [('manifest.bin',manifest),('original.bin',data)]:
 with (folder/name).open('xb') as f:f.write(value);f.flush();os.fsync(f.fileno())
def descriptor(ack,name,ref):return {'proof':{'kind':'original_full_hash_ACK','source':str(job/'full-archive'),'ACK':ack},'expected_ACK':ack,'reference':ref,'materialized':str(folder/name)}
v={'actual_source_case':view['run_id'],'manifest':descriptor(m,'manifest.bin',{'sha256':m['sha256'],'bytes':m['bytes'],'path':m['object']}),'original':descriptor(a,'original.bin',ref),'source_catalog_sha256':sha(OLD/'reports/case-0/COMPLETE_ORIGINAL_CATALOG.json'),'old_originals_seal_sha256':sha(OLD/'reports/case-0/FAILED_CASE_ORIGINALS_SEALED.json'),'source_kind':'REAL_V23_RETAINED_BYTES_AND_ACTUAL_MATCHING_CHECKPOINT_MANIFEST_ACK','new_GPU_or_science_evidence':False}
with (ROOT/'CPU_INPUTS.json').open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
print(json.dumps({'real_original_bytes':len(data),'real_manifest_bytes':len(manifest),'GPU':0,'SSH':0}))
