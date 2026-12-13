"""Owned DM4 publication without the legacy per-action writer hook."""
import hashlib
import json
import os
from pathlib import Path
import uuid


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def sync_directory(path):
    if os.name=='posix':
        fd=os.open(path,os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def atomic(path, writer, *, durable=True, replace=True):
    path=Path(path)
    # Every caller targets a freshly allocated private capsule or immutable
    # local receipt, never a legacy path or an external machine file.
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.partial')
    path.parent.mkdir(parents=True,exist_ok=True)
    with temporary.open('xb') as stream:
        writer(stream)
        if durable:
            stream.flush()
            os.fsync(stream.fileno())
    if replace:
        os.replace(temporary,path)
    else:
        os.link(temporary,path)
        temporary.unlink()
    if durable:
        sync_directory(path.parent)


def atomic_json(path,value,*,durable=True,replace=True):
    data=(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode('utf-8')
    atomic(path,lambda stream:stream.write(data),durable=durable,replace=replace)


def atomic_torch_save(path,value,*,replace=True):
    import torch
    atomic(path,lambda stream:torch.save(value,stream),replace=replace)
