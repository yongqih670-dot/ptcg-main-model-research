"""Durable DM4 recovery points and coarse complete-BO3 archives."""
import gzip
import io
import os
from pathlib import Path
import shutil
import time

import torch

from .framework_v2_training import semantic_digest
from .dm4_io import atomic_json, atomic_torch_save, sha256, sync_directory
from .io import utcnow
from .tr17_rl_core import rng_state, restore_rng


GIB = 2**30


def descriptor(job, path):
    return {'path':path.relative_to(job).as_posix(),'bytes':path.stat().st_size,'sha256':sha256(path)}


def verified(job, entry):
    path = (job/entry['path']).resolve()
    if not path.is_relative_to(job) or path.stat().st_size != entry['bytes'] or sha256(path)!=entry['sha256']:
        raise ValueError('Original DM4 recovery object differs')
    return path


def load_checkpoint(job, entry):
    raw = torch.load(verified(job,entry),map_location='cpu',weights_only=False)
    wanted = raw.pop('semantic_sha256')
    if wanted != semantic_digest(raw):
        raise ValueError('Full DM4 checkpoint model, Adam, RNG and cursor semantic digest differs')
    raw['semantic_sha256']=wanted
    return raw


def restore(model, optimizer, raw):
    model.load_state_dict(raw['model'],strict=True)
    optimizer.load_state_dict(raw['optimizer'])
    restore_rng(raw['rng'])
    actual=[model.state_dict(),optimizer.state_dict(),rng_state()]
    expected=[raw['model'],raw['optimizer'],raw['rng']]
    if semantic_digest(actual)!=semantic_digest(expected):
        raise ValueError('Fresh DM4 model, Adam or CUDA/CPU RNG differs')


class Journal:
    def __init__(self, job, config, recheck):
        self.job = job.resolve()
        self.config = config
        self.recheck = recheck
        self.folder = self.job/'dm4-objects'
        self.folder.mkdir(exist_ok=True)
        self.index = self.job/'DM4_OBJECT_INDEX.json'
        self.entries = []
        self.points = []
        self.rows = []
        self.last_flush = time.monotonic()
        self.last_checkpoint = None
        self.gaps = []
        self.durable_seconds = 0.

    def _admit(self, anticipated=256*2**20):
        if shutil.disk_usage(self.job).free < 20*GIB + anticipated:
            raise OSError('DM4 would cross the 20 GiB physical reserve')
        if sum(item['bytes'] for item in self.entries)+anticipated > self.config['new_artifacts_max_bytes']:
            raise OSError('DM4 measured capsule capacity would be exceeded')

    def _publish(self):
        atomic_json(self.index,{'run_id':self.config['run_id'],'objects':self.entries,'recovery_points':self.points[-2:],
                               'reliable_checkpoint_gaps_seconds':self.gaps,'policy_preserves_every_unACKed_object':True})
        sync_directory(self.job)

    def observe(self, row):
        r=row['summary']
        if r['branch']!=self.config['dm5_branch'] or r['series_uid']!=[r['branch'],r['series_id']]:
            raise ValueError('Cross branch rollout')
        if self.rows and (self.rows[-1]['summary']['series_id']+1!=r['series_id']
                        or self.rows[-1]['summary']['policy_version']!=r['policy_version']):
            raise ValueError('Duplicate BO3 or mixed versions')
        self.rows.append(row)

    def flush(self, state, *, force=False):
        if not self.rows or (not force and len(self.rows)<16 and time.monotonic()-self.last_flush<600):
            return
        self._admit()
        began=time.monotonic()
        previous, end = self.rows[0]['summary']['series_id'], self.rows[-1]['summary']['series_id']
        path=self.folder/f'rollouts-{previous:06d}-{end:06d}.pt.gz'
        temporary=path.with_suffix('.partial')
        with temporary.open('xb') as raw:
            with gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0,compresslevel=1) as zipped:
                torch.save(self.rows,zipped)
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(temporary,path)
        sync_directory(self.folder)
        record={'kind':'rollout','branch':state['branch'],'learner_version':state['version'],'first':previous,'last':end,'BO3':len(self.rows),**descriptor(self.job,path)}
        self.entries.append(record)
        if end+1!=state['cursor'] or len(self.rows)!=end-previous+1 or self.rows[-1]['summary']['policy_version']!=str(state['version']):
            raise ValueError('Uncommitted, duplicate or wrong-version tail')
        state['pending_objects'].append(record)
        self.rows.clear()
        self._publish()
        self.last_flush=time.monotonic()
        self.durable_seconds+=self.last_flush-began

    def save(self, model, optimizer, state):
        began=time.monotonic()
        self._admit()
        self.recheck()
        self.flush(state,force=True)
        generation=len(self.points)
        raw={'run_id':self.config['run_id'],'configuration_sha256':self.config['plan_sha256'],
            'generation':generation,'model':model.state_dict(),'optimizer':optimizer.state_dict(),
            'rng':rng_state(),'state':state}
        raw['semantic_sha256']=semantic_digest(raw)
        path=self.folder/f'checkpoint-{generation:05d}.pt'
        atomic_torch_save(path,raw,replace=False)
        sync_directory(self.folder)
        record={'kind':'checkpoint','generation':generation,'version':state['version'], 'cursor':state['cursor'],
                 'unique':state['unique'],'complete_BO3':state['complete_BO3'],'at':utcnow(),**descriptor(self.job,path)}
        self.entries.append(record)
        self.points.append(record)
        self._publish()
        completed=time.monotonic()
        if self.last_checkpoint is not None:
            gap=completed-self.last_checkpoint
            self.gaps.append(gap)
            self._publish()
            if gap>800:
                raise RuntimeError(f'Reliable checkpoint gap is {gap:.3f} s, above 800 s')
        self.last_checkpoint=completed
        self.durable_seconds+=completed-began
        return record

    def due(self, next_seconds=0):
        return self.last_checkpoint is None or time.monotonic()-self.last_checkpoint+next_seconds>=740

    def pending(self, state):
        decisions=[]
        recorded_series=[]
        for entry in state['pending_objects']:
            with gzip.open(verified(self.job,entry),'rb') as stream:
                records=torch.load(io.BytesIO(stream.read()),map_location='cpu',weights_only=False)
            if (entry['branch']!=state['branch'] or entry['learner_version']!=state['version']
               or any(row['summary']['branch']!=state['branch'] or row['summary']['policy_version']!=str(state['version']) for row in records)):
                raise ValueError('Stale rollout')
            if len(records)!=entry['BO3']:
                raise ValueError('Complete BO3 count differs from the archived shard')
            recorded_series.extend(record['summary']['series_id'] for record in records)
            decisions.extend(d for record in records for trajectory in record['trajectories'] for d in trajectory['decisions'])
        if recorded_series and (recorded_series!=list(range(recorded_series[0],state['cursor']))
                or {d['policy_version'] for d in decisions}!={str(state['version'])}):
            raise ValueError('Checkpoint pending rollouts are not the unique complete tail of its learner version')
        start=state['updates'][-1]['until_cursor'] if state['updates'] else 3670
        if (recorded_series!=list(range(start,state['cursor'])) or state['cursor']-3670!=state['complete_BO3']
                or any(d['decision_namespace']!='DM5/'+state['branch'] for d in decisions)):
            raise ValueError('Checkpoint gap or branch identity mismatch')
        return decisions
