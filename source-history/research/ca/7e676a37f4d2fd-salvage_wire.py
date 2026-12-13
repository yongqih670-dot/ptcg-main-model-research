"""Recover only COMPLETE full-hash objects from the interrupted original wire.
Never label a truncated aggregate as a complete census or successful transfer.
"""
import base64,hashlib,json,pathlib,time
R=pathlib.Path(__file__).resolve().parent
def main():
    started=time.monotonic();wire=next((R/'reports').glob('wire-archive-*.stdout'));text=wire.read_text(encoding='utf-8')
    prefix='"files":[';pos=text.index(prefix)+len(prefix);decoder=json.JSONDecoder();rows=[];folder=R/'originals';folder.mkdir(exist_ok=True)
    while pos<len(text):
        while pos<len(text) and text[pos] in ' \r\n\t,':pos+=1
        try:row,end=decoder.raw_decode(text,pos)
        except json.JSONDecodeError:break
        rel=pathlib.PurePosixPath(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
        data=base64.b64decode(row['data'],validate=True);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
        path=folder/str(rel);path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(data);f.flush();__import__('os').fsync(f.fileno())
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
        rows.append({k:v for k,v in row.items() if k!='data'});pos=end
    result={'status':'PARTIAL_TRANSPORT_COMPLETE_OBJECTS_ONLY','wire':str(wire),'wire_sha256':hashlib.sha256(wire.read_bytes()).hexdigest(),
        'wire_bytes':wire.stat().st_size,'decoded_complete_objects':len(rows),'verified_raw_bytes':sum(r['bytes'] for r in rows),
        'files':rows,'last_complete_object_offset':pos,'full_original_namespace_locally_complete':False,
        'final_server_census_received':False,'no_incomplete_object_adopted':True,
        'remaining_full_originals':'Retained in the owned server namespace. Subsequent single forensic SSH attempt was connection-closed before any data. No further network/archival retry is authorized in this component run.'}
    (R/'reports/PARTIAL_ORIGINAL_RECOVERY.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (R/'reports/CPU-local-wire-recovery.json').write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-started,'method':'Actual offline full-object decode and original SHA checks from preserved truncated wire; no network or task rerun'}),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='files'}))
if __name__=='__main__':main()
