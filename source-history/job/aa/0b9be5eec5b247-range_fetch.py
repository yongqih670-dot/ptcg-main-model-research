"""Resumable, bounded HTTP ranges with exact Content-Range and final SHA256."""
import hashlib
from pathlib import Path
import re
import shutil
import ssl
import time
import urllib.request
from .io import atomic_json,read_json,sha256


def fetch_verified(url,destination,size,digest,deadline,progress=None,chunk_bytes=4*1024**2):
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    if not re.fullmatch('[0-9a-f]{64}',digest) or type(size) is not int or size<=0:raise ValueError('Invalid download identity')
    if not url.startswith('https://'):raise ValueError('Only HTTPS artifacts allowed')
    if destination.exists():
        if destination.stat().st_size!=size or sha256(destination)!=digest:raise ValueError('Existing artifact checksum differs')
        return destination
    partial=destination.with_suffix(destination.suffix+'.partial');journal=destination.with_suffix(destination.suffix+'.ranges.json')
    state={'url':url,'bytes':size,'sha256':digest,'etag':None,'chunks':[]}
    offset=0
    if journal.exists():
        saved=read_json(journal)
        if any(saved[k]!=state[k] for k in ['url','bytes','sha256']):raise ValueError('Download resume identity changed')
        with partial.open('rb') as src:
            for chunk in saved['chunks']:
                if chunk['offset']!=offset:raise ValueError('Noncontiguous download journal')
                block=src.read(chunk['bytes'])
                if len(block)!=chunk['bytes'] or hashlib.sha256(block).hexdigest()!=chunk['sha256']:
                    raise ValueError('Committed download chunk changed')
                offset+=len(block)
        state=saved
        if partial.stat().st_size!=offset:
            # Only an uncommitted append in this private download is discarded.
            with partial.open('r+b') as dst:dst.truncate(offset)
    elif partial.exists():raise ValueError('Unidentified partial artifact')
    import certifi
    context=ssl.create_default_context(cafile=certifi.where())
    while offset<size:
        if time.time()>deadline-30:raise TimeoutError('Download cap reached with resumable chunks preserved')
        count=min(chunk_bytes,size-offset)
        if shutil.disk_usage(destination.parent).free-count<20*2**30:raise OSError('Download disk reserve reached')
        headers={'Range':f'bytes={offset}-{offset+count-1}','Accept-Encoding':'identity'}
        if state['etag']:headers['If-Range']=state['etag']
        error=None
        for attempt in range(3):
            if time.time()>deadline-30:raise TimeoutError('Download deadline reached')
            try:
                request=urllib.request.Request(url,headers=headers)
                with urllib.request.urlopen(request,timeout=min(45,max(1,deadline-time.time()-20)),context=context) as response:
                    expected=f'bytes {offset}-{offset+count-1}/{size}'
                    if response.status!=206 or response.headers.get('Content-Range')!=expected:
                        raise ValueError('Server did not honor exact artifact byte range')
                    etag=response.headers.get('ETag')
                    if state['etag'] and etag!=state['etag']:raise ValueError('Artifact entity changed during download')
                    block=response.read(count+1)
                    if len(block)!=count:raise OSError('Truncated artifact byte range')
                break
            except ValueError:raise
            except (OSError,TimeoutError) as exc:
                error=exc
                if attempt==2:raise
                time.sleep(1)
        with partial.open('ab') as dst:dst.write(block);dst.flush();__import__('os').fsync(dst.fileno())
        state['etag']=etag;state['chunks'].append({'offset':offset,'bytes':count,'sha256':hashlib.sha256(block).hexdigest()})
        offset+=count;atomic_json(journal,state)
        if progress:progress(offset,size)
    if sha256(partial)!=digest:raise ValueError('Complete artifact differs from official SHA256')
    partial.replace(destination)
    return destination
