"""Reconcile complete post-checkpoint BO3 commits without replaying updates."""
import gzip
import torch
from .control import ROOT,read,sha,inside


def recover_tail(source_run,saved):
    pending=list(saved['pending']);completed=list(saved['completed']);excluded=list(saved['excluded'])
    cursor=saved['next_series_id'];rng=saved['rng'];sampler=saved['sampler_rng'];replayed=[]
    for path in sorted(source_run.glob('series-*.json')):
        row=read(path);sid=row['series_id']
        if sid<cursor:continue
        if sid!=cursor:raise ValueError('Committed BO3 tail has an unexplained cursor gap')
        if row['statuses']!=['DONE','DONE'] or int(row['policy_version'])!=saved['version']:
            raise ValueError('Tail incomplete or from another policy; select latest full checkpoint')
        trajectory=inside(row['trajectory_path'])
        if sha(trajectory)!=row['trajectory_sha256']:raise ValueError('Tail trajectory hash differs')
        with gzip.open(trajectory,'rb') as stream:data=torch.load(stream,map_location='cpu',weights_only=False)
        batch=data['decisions']
        if any(d['series_id']!=sid or int(d['policy_version'])!=saved['version'] for d in batch):raise ValueError('Tail decision identity differs')
        if data['summary']['statuses']!=['DONE','DONE']:raise ValueError('Tail payload lacks complete BO3')
        pending.extend(batch);completed.append({'series_id':sid,'summary_path':str(path.relative_to(ROOT)),'summary_sha256':sha(path)})
        rng=data['rng_after'];sampler=data['sampler_rng_after'];cursor+=1;replayed.append(sid)
    marker=source_run/'inflight.json'
    if marker.exists():
        item=read(marker);sid=item['series_id']
        if sid>=cursor:
            if sid!=cursor:raise ValueError('Unfinished BO3 cursor gap')
            excluded.append({'series_id':sid,'reason':'unfinished_native_BO3_recovery'});cursor=sid+1
    return dict(pending=pending,completed=completed,excluded=excluded,next_series_id=cursor,rng=rng,sampler_rng=sampler,replayed=replayed)
