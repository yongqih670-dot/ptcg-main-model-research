"""Bounded range download of one official PyPI wheel with published SHA-256.

Designed for connections that silently truncate large pip downloads. No hash
check bypass; partial chunks are discarded and the final file is exposed only
after complete byte-length and digest verification.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,sha256,utcnow


def main():
    p=argparse.ArgumentParser();p.add_argument('package',choices=['catboost','scipy']);p.add_argument('version');a=p.parse_args()
    started=time.monotonic();deadline=started+600
    response=requests.get(f'https://pypi.org/pypi/{a.package}/{a.version}/json',timeout=30);response.raise_for_status()
    wheels=[x for x in response.json()['urls'] if x['filename'].endswith('cp312-cp312-win_amd64.whl')]
    if len(wheels)!=1:raise RuntimeError('Expected exactly one CPython 3.12 Windows wheel')
    item=wheels[0];url=item['url'];expected=item['digests']['sha256'];total=item['size']
    if urlparse(url).hostname!='files.pythonhosted.org' or total>200*2**20:raise RuntimeError('Unexpected wheel source or size')
    folder=ROOT/'research/environment/wheels';target=folder/item['filename'];part=target.with_suffix('.whl.part')
    metadata=target.with_suffix('.download.json')
    if target.exists():
        if target.stat().st_size==total and sha256(target)==expected:
            print(json.dumps({'status':'already_verified','file':target.name}));return
        raise RuntimeError('Existing completed wheel has unexpected digest')
    if metadata.exists():
        old=json.loads(metadata.read_text(encoding='utf-8'))
        if old['expected_sha256']!=expected or old['expected_bytes']!=total:raise RuntimeError('Partial source identity differs')
    atomic_json(metadata,{'source':url,'expected_sha256':expected,'expected_bytes':total,'at':utcnow(),'status':'downloading'})
    offset=part.stat().st_size if part.exists() else 0
    chunk_size=4*2**20
    if offset>total:raise RuntimeError('Partial file oversized')
    while offset<total:
        end=min(offset+chunk_size,total)-1;chunk=None;errors=[]
        for attempt in range(3):
            if time.monotonic()>deadline:raise TimeoutError('Download hard deadline reached')
            try:
                r=requests.get(url,headers={'Range':f'bytes={offset}-{end}','Accept-Encoding':'identity'},timeout=(15,45))
                if r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {offset}-{end}/{total}':
                    raise RuntimeError('Server did not honor the exact byte range')
                if len(r.content)!=end-offset+1:raise RuntimeError('Truncated byte range')
                chunk=r.content;break
            except (requests.RequestException,RuntimeError) as exc:
                errors.append(type(exc).__name__+': '+str(exc));time.sleep(min(2**attempt,4))
        if chunk is None:raise RuntimeError('Byte range failed: '+str(errors))
        with part.open('ab') as f:
            f.write(chunk);f.flush();__import__('os').fsync(f.fileno())
        offset+=len(chunk)
        print(json.dumps({'file':target.name,'verified_range_bytes':offset,'expected_bytes':total}),flush=True)
    actual=sha256(part)
    if actual!=expected:raise RuntimeError('Complete wheel SHA-256 mismatch; partial retained for diagnosis')
    part.replace(target)
    atomic_json(metadata,{'source':url,'expected_sha256':expected,'actual_sha256':actual,'expected_bytes':total,
        'actual_bytes':target.stat().st_size,'at':utcnow(),'status':'verified','seconds':time.monotonic()-started})
    print(json.dumps({'file':target.name,'status':'verified','sha256':actual}),flush=True)


if __name__=='__main__':main()
