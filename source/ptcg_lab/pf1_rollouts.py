"""Immutable complete BO3 inputs, lossless original-byte archive evidence."""
from pathlib import Path
import gzip,hashlib,json,os,shutil
import torch
from .io import sha256,atomic_json,utcnow
from .tensor_io import atomic_torch_save

def store(job,output,arm,series_id,model_revision,policy_version,trajectories,rng,sampler_rng,public_trace):
    job=Path(job);output=Path(output);raw=job/'rollouts-original'/f'{series_id:06}.pt';raw.parent.mkdir(exist_ok=True)
    value={'schema':'PF1_original_complete_BO3_v1','arm':arm,'series_id':series_id,'model_revision':model_revision,'policy_version':policy_version,'trajectories':trajectories,'public_learner_observations':public_trace,'RNG_after':rng,'CPU_sampler_RNG_after':sampler_rng}
    atomic_torch_save(raw,value,replace=False);folder=output/'rollouts';folder.mkdir(exist_ok=True);encoded=folder/f'{series_id:06}.pt.gz';assert not encoded.exists()
    with raw.open('rb') as source,gzip.open(encoded,'xb',compresslevel=1) as target:shutil.copyfileobj(source,target,262144)
    with encoded.open('r+b') as stream:os.fsync(stream.fileno())
    return {'arm':arm,'series_id':series_id,'model_revision':model_revision,'policy_version':policy_version,'complete_decisions':sum(len(t['decisions']) for t in trajectories),'relative_path':encoded.relative_to(job).as_posix(),'canonical_path':encoded.relative_to(job/'control').as_posix(),
            'encoded_sha256':sha256(encoded),'encoded_bytes':encoded.stat().st_size,'original_sha256':sha256(raw),'original_bytes':raw.stat().st_size,'original_source_relative_path':raw.relative_to(job).as_posix()}

def acknowledged(job,row):
    path=Path(job)/'rollout-acks'/(row['encoded_sha256']+'.json')
    return path.exists() and json.loads(path.read_text())['rollout_object']==row


def recover_tail(root,output,state,arm):
    from .io import read_json
    from .pf1_checkpoint import restore_rng
    path=Path(output)/'ROLLOUT_MANIFEST.json'
    if not path.exists():return None,[]
    rows=read_json(path)['objects'];known=state['rollouts_manifest'];assert rows[:len(known)]==known
    tail=rows[len(known):]
    if tail:assert state['partial_PPO'] is None,'A later complete recovery point is required before adopting sampling after a partial PPO'
    last=None
    for row in tail:
        assert row['arm']==arm and row['series_id']==state['cursor'] and row['model_revision']==state['model_revision'] and row['policy_version']==state['version']
        encoded=Path(root)/row['canonical_path'];assert sha256(encoded)==row['encoded_sha256']
        with gzip.open(encoded,'rb') as source:raw=source.read()
        assert len(raw)==row['original_bytes'] and hashlib.sha256(raw).hexdigest()==row['original_sha256']
        import io
        value=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)
        assert all(value[k]==row[k] for k in ('arm','series_id','model_revision','policy_version'))
        decisions=[d for t in value['trajectories'] for d in t['decisions']];assert len(decisions)==row['complete_decisions']
        state['pending'].extend(decisions);state['sampled_decisions']+=len(decisions);state['cursor']+=1;known.append(row);last=value
    return last,tail
