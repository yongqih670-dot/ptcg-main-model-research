"""Recover only missing server inputs from already retained local originals."""
from pathlib import Path
import gzip,hashlib,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
s=read_json(ROOT/'research/autonomy/state.json');assert s['active_job'] is None
assert read_json(OUT/'CPU-acceptance.json')['full_state_exact']
spec=read_json(OUT/'performance-inputs.prepared.json');cache=OUT/'performance-input-cache';cache.mkdir(exist_ok=True)
started=time.monotonic();uploads=[];written=0
for row in spec['references']:
    if row['available_original_server_object']:
        row['runtime']={'kind':'existing_server','path':row['server_source_path']}
        continue
    name=row['sha256']+'.blob';dest=cache/name
    if not dest.exists():
        h=hashlib.sha256();count=0
        if row.get('local_archive'):
            archive=row['local_archive'];src=ROOT/archive['archive_root']/archive['archive_relative']
            ack=archive.get('ack')
            if ack:assert sha256(ROOT/ack['path'])==ack['sha256']
            stream=gzip.open(src,'rb')
        else:stream=(ROOT/row['local_source_path']).open('rb')
        with stream, dest.open('xb') as target:
            for block in iter(lambda:stream.read(2**20),b''):
                target.write(block);h.update(block);count+=len(block)
        assert (h.hexdigest(),count)==(row['sha256'],row['bytes']),row['key'];written+=count
    assert dest.stat().st_size==row['bytes'] and sha256(dest)==row['sha256'],row['key']
    target='framework-v2-inputs/'+name
    row['runtime']={'kind':'uploaded_input_job','path':target}
    uploads.append(dict(local_path=dest.relative_to(ROOT).as_posix(),path=target,sha256=row['sha256'],bytes=row['bytes']))
spec['source_immutable_originals_modified']=False
atomic_json(OUT/'performance-fixture.json',spec)
fixture=OUT/'performance-fixture.json';uploads.append(dict(local_path=fixture.relative_to(ROOT).as_posix(),
    path='framework-v2-inputs/fixture.json',sha256=sha256(fixture),bytes=fixture.stat().st_size))
atomic_json(OUT/'performance-upload-list.json',uploads)
atomic_json(OUT/'performance-local-input-preparation.json',dict(at=utcnow(),actual_controller_wall_seconds=time.monotonic()-started,
    missing_raw_objects=len(uploads)-1,new_raw_bytes_written=written,objects_reused_on_server=21,
    fixture_sha256=sha256(fixture),originals_deleted=0,scientific_decision_credit=0,
    uploads_performed=False,original_full_archives_reused=True))
print({'missing_raw_objects':len(uploads)-1,'new_raw_bytes_written':written,'wall_seconds':time.monotonic()-started,
    'server_uploads_performed':False})
