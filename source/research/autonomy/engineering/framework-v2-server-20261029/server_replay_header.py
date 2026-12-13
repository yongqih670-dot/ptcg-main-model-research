"""Same frozen 48BO3/8203decisions, CPU engineering only, actual network ACKs."""
import argparse,contextlib,copy,hashlib,json,os,random,shutil,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
os.environ['MKL_CBWR']='COMPATIBLE'
import numpy as np
import psutil,torch
from .fo_v2.durable import Capacity,Objects,atomic_json,read,safe,exclusive,HashEvidence
from .fo_v2.checkpoint import Checkpoints,split_legacy
from .fo_v2.archive import AsyncArchive
from .fo_v2.bundle import validate
from .fo_v2.io_budget import ReadEnvelope
from .fo_v2.transactional import TransactionalObjects as Objects
from .framework_v2_network import NetworkTransport
from .rl_core import optimizer_for,UNUSED,gae,ppo_step,rng_state,evaluate_decisions
from .archive_prefix import canonical_hash,compact_record,fixed_statistics
from .archive_state import initial_state,advance_state
from .training_checkpoint import initialize_recovery,publish_training_checkpoint,load_training_checkpoint,pending_references
from .bounded_io import WriteContext
from .ppo_accounting import update_decisions,ACCOUNTING

ROOT=OUTER_JOB=V2=TICKET=WORKSPEC=CASE_READER=INPUT_JOB=None
RETAINED_HDD1_BYTES=0
def guard():
    if time.time()>=float(os.environ['PTCG_JOB_DEADLINE_UNIX']):raise TimeoutError('Finite engineering payload ended')
    path=OUTER_JOB/'manual-training-control.json'
    if path.exists():
        c=read(path)
        if (c.get('run_id'),c.get('lease_epoch'))!=(TICKET['run_id'],TICKET['lease_epoch']):raise ValueError('Foreign stop')
        if c.get('command')=='stop':raise InterruptedError('User stopped engineering')
    if shutil.disk_usage(ROOT).free<20*2**30:raise OSError('Physical reserve')
def progress(stage,**extra):
    atomic_json(OUTER_JOB/'framework-v2-progress.json',dict(stage=stage,at_unix=time.time(),**extra))
def full_hash(path):
    return CASE_READER.sha256(path),Path(path).stat().st_size

def drain_with_ticket(outbox):
    # A fixed 600-second local transport drain is shorter than the measured
    # real network transfer. The existing immutable ticket remains the bound;
    # this does not extend it or exempt any archive work from accounting.
    guard()
    remaining=float(os.environ['PTCG_JOB_DEADLINE_UNIX'])-time.time()
    if remaining<=0:raise TimeoutError('Finite engineering payload ended')
    outbox.drain(maximum_wait=remaining)
def load_paced(path,reader):
    with reader.open(path) as stream:return torch.load(stream,map_location='cpu',weights_only=False)
def resolve(key):
    from .server_workspace import inside
    ref=next(r for r in WORKSPEC['references'] if r['key']==key);runtime=ref['runtime']
    path=inside(ROOT,runtime['path']) if runtime['kind']=='existing_server' else inside(ROOT,INPUT_JOB/'control'/runtime['path'])
    if path.stat().st_size!=ref['bytes']:raise ValueError('Fixed original input size differs')
    return path,ref
def read_reference(key):
    path,ref=resolve(key);parts=[];h=hashlib.sha256();count=0
    with CASE_READER.open(path) as stream:
        for block in iter(lambda:stream.read(2**20),b''):parts.append(block);h.update(block);count+=len(block)
    if (h.hexdigest(),count)!=(ref['sha256'],ref['bytes']):raise ValueError('Frozen original input changed')
    return b''.join(parts)
def prepare_public_catalog(root,job,reference,reader):
    from .server_workspace import inside
    source=inside(root,reference['source_path']);target=inside(root,job/'control/ptcg_lab/public_cg/metadata.json')
    if source.stat().st_size!=reference['bytes']:raise ValueError('Pinned public catalog size differs')
    if target.exists():
        if reader.sha256(target)!=reference['sha256']:raise ValueError('Existing public catalog differs')
        return
    target.parent.mkdir(parents=True,exist_ok=True);h=hashlib.sha256();count=0
    with reader.open(source) as stream,target.open('xb') as output:
        for block in iter(lambda:stream.read(2**20),b''):output.write(block);h.update(block);count+=len(block)
        output.flush();os.fsync(output.fileno())
    if (h.hexdigest(),count)!=(reference['sha256'],reference['bytes']):raise ValueError('Exact public catalog bytes differ')
def real_fixture():
    import io
    from .rl_core import RLFeatures
    sample=torch.load(io.BytesIO(read_reference('audit')),map_location='cpu',weights_only=False)
    bundle=ROOT/WORKSPEC['original_bundle_server_path'];features=RLFeatures(bundle)
    from ptcg.rl.model import PTCGTransformer,arch_from_state_dict
    actor=PTCGTransformer(**arch_from_state_dict(sample['model'],heads=8),critic='blind')
    actor.load_state_dict(sample['model'],strict=True);actor.eval()
    return actor,features,sample['fixture'],{'sha256':next(r['sha256'] for r in WORKSPEC['references'] if r['key']=='audit')}
def link_retained(source,destination):
    source=Path(source);destination=Path(destination)
    if not source.resolve().is_relative_to(OUTER_JOB) or not destination.resolve().is_relative_to(OUTER_JOB):raise ValueError('Retention link escaped own job')
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        if full_hash(source)!=full_hash(destination):raise ValueError('Retention alias differs')
    else:os.link(source,destination)

