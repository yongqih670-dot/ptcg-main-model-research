"""One atomic serialization route for learner, rollout and league tensors."""
import os
from pathlib import Path
import uuid
from .bounded_io import environment_context
from .bounded_read import environment_read_context


def atomic_torch_save(path,value,*,write_context=None,replace=True):
    import torch
    context=write_context or environment_context()
    if context is not None:return context.atomic_write(path,lambda stream:torch.save(value,stream),replace=replace)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.partial')
    with temporary.open('xb') as stream:
        torch.save(value,stream);stream.flush();os.fsync(stream.fileno())
    if replace:os.replace(temporary,path)
    else:os.link(temporary,path);temporary.unlink()
    return {'path':str(path),'atomic_publication':True,'application_paced':False}


def load_torch(path,*,read_context=None,**options):
    import torch
    context=read_context or environment_read_context()
    if context is None:return torch.load(path,**options)
    if options.get('mmap'):raise ValueError('Native mmap would bypass paced checkpoint reads')
    with context.open(path) as stream:return torch.load(stream,**options)
