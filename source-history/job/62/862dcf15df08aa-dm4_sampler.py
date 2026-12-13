"""Independent official CPU engines and frozen per-worker opponent caches."""
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import multiprocessing as mp
import multiprocessing.util
import json
import os
from pathlib import Path
import random
import time

from .dm4_io import sha256


WORKER = None


def load_worker(config):
    import torch
    from .tr17_collector import Engine
    from .dm4_fast_model import load_actor

    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    torch.set_num_threads(1)
    control, job, root = (Path(config[key]) for key in ('control','job','root'))
    bundle = control / config['bundle_path']
    actor, features = load_actor(bundle, config['parent_model_sha256'], config['model_extensions'], 'cpu')
    engine = Engine(root, control, job/f'engine-{os.getpid()}.log', config['engine_manifest_sha256'])
    multiprocessing.util.Finalize(engine, engine.close, exitpriority=10)
    deck = list(map(int,(bundle/'deck.csv').read_text(encoding='utf-8-sig').split()))
    global WORKER
    WORKER = {'actor':actor,'features':features,'deck':deck,'engine':engine,'loaded':None,
              'branch':config['dm5_branch'],'fixed_models':{},'history_models':OrderedDict(),'control':control,'clock':config['deadline_unix'],
              'shared_status':job/'DM4_RESOURCE_STATUS.json' if config.get('job_kind')=='PPO' else None,
              'stop_signal':job/'DM4_WORKER_STOP.json'}


def sample(task):
    import torch
    from .public_agent import create_agent
    from .tr17_collector import collect_series
    from .tr17_sampling import CPUActorRNG

    w = WORKER
    actor, features = w['actor'], w['features']
    version, model_path = task['version'], Path(task['learner_model_path'])
    if w['loaded'] != (version, str(model_path)):
        state = torch.load(model_path, map_location='cpu', weights_only=True)
        actor.base._frozen_tables=None
        actor.load_state_dict(state,strict=True)
        actor.freeze_tables()
        w['loaded'] = (version,str(model_path))
    spec = task['opponent']
    seat = task['series_id'] % 2
    other = create_agent(spec, None, 1 - seat, task['seed'])
    import hashlib
    entry=w['control']/spec['path']
    key=(spec['model_sha256'],spec['exact_deck_sha256'],spec['path'],spec['kind'],
         hashlib.sha256(json.dumps([spec.get('model_extensions'),spec.get('feature_schema'),spec.get('files')],sort_keys=True).encode()).hexdigest())
    if hashlib.sha256(json.dumps(sorted(other.deck),separators=(',',':')).encode()).hexdigest()!=spec['exact_deck_sha256']:raise ValueError('Deck cache binding')
    if task['snapshot_opponent']:
        history = w['history_models']
        key = (w['branch'],)+key
        if key not in history:
            source = w['control']/spec['path']/'model.pt'
            if sha256(source)!=spec['model_sha256']:raise ValueError('Changed snapshot before load')
            model = deepcopy(actor)
            model.base._frozen_tables = None
            model.load_state_dict(torch.load(source, map_location='cpu', weights_only=True), strict=True)
            model.freeze_tables()
            history[key]=(model,features)
            if len(history)>5:
                history.popitem(last=False)
        history.move_to_end(key)
        other.model,other.features=history[key]
    elif key in w['fixed_models']:
        other.model,other.features=w['fixed_models'][key]
    rng=torch.Generator(device='cpu').manual_seed(task['seed'])
    deadline=w['clock']
    observe_after=0.
    def within_ticket():
        nonlocal observe_after
        if time.time()>deadline or w['stop_signal'].exists():
            raise TimeoutError('Native BO3 exceeded the finite DM4 worker deadline')
        status=w['shared_status']
        if status is None or time.monotonic()<observe_after:
            return
        while True:
            gate=json.loads(status.read_bytes())
            if gate['command']=='run' and gate['allowed_CPU_quota']==4:
                observe_after=time.monotonic()+1.
                return
            if time.time()>deadline or w['stop_signal'].exists():
                raise TimeoutError('Incomplete native BO3 stopped while shared capacity was unavailable')
            time.sleep(.5)
    trajectories, row = collect_series(w['engine'],actor,features,w['deck'],other,seat,task['series_id'],str(version),
                                       control=within_ticket,actor_chooser=CPUActorRNG(rng.get_state()).choose)
    if not task['snapshot_opponent'] and other.model is not None:
        w['fixed_models'][key]=(other.model,other.features)
    if (row['opponent_identity']['id']!=spec['id'] or row['opponent_identity']['model_sha256']!=spec['model_sha256']
        or other.invalid or any(v.get('random_fallback_calls') for v in row['opponent_diagnostics'])):
        raise ValueError('Fixed opponent identity, validity or fallback')
    row.update(slot=task['slot'],series_uid=[w['branch'],task['series_id']])
    row.pop('sample_observations', None)
    row.update(branch=w['branch'],opponent_model=spec['model_sha256'],opponent_deck=spec['exact_deck_sha256'],opponent=spec['id'],sampler_seed=task['seed'],completed_unix=time.time())
    if row['statuses'] != ['DONE','DONE'] or row['rounds'] not in (2,3):
        raise ValueError('Only completed legal native BO3 may enter DM4 training')
    for trajectory in trajectories:
        for decision in trajectory['decisions']:
            decision['decision_namespace']='DM5/'+w['branch']
    return {'summary':row,'trajectories':trajectories}


def pool(config):
    workers=min(config['CPU_cores'] - 1,6)
    if workers < 1:
        raise ValueError('DM4 sampling needs the controller and at least one native worker')
    return ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),
                               initializer=load_worker,initargs=(config,))


def tasks(state, protocol, amount, snapshot, sample_rng):
    start=state['cursor']
    fixed=protocol['fixed_opponents']
    latest=state['history'][-1]
    history=state['history'][:-1] or [latest]
    weights=protocol['self_weights']
    rows=[]
    for series in range(start,start+amount):
        seed=int(sample_rng.integers(0,2**63-1))
        rng=random.Random(seed)
        choices=[latest['actor'], *(item['actor'] for item in history), *fixed]
        distribution=[weights['latest_self'], *([weights['history_self']/len(history)]*len(history)),
                      *(spec['weight'] for spec in fixed)]
        index=rng.choices(range(len(choices)),weights=distribution)[0]
        if protocol.get('engineering_probe'):
            offset=series-3670
            if offset<len(fixed):index=1+len(history)+offset
            elif offset==len(fixed):index=0
            elif offset==len(fixed)+1:index=1
        spec=choices[index]
        if index<=len(history):
            # DM4 history descriptors retain DM2's unused files map. Bind actual historical bytes instead.
            spec={**spec,'files':{'model.pt':spec['model_sha256'],'deck.csv':sha256(Path(snapshot).parent/'deck.csv')}}
        rows.append({'slot':'latest_self' if index==0 else 'history_self' if index<=len(history) else 'fixed',
                     'series_id':series,'version':state['version'],'learner_model_path':str(snapshot),
                     'opponent':spec,'snapshot_opponent':index<=len(history),'seed':seed})
    return rows


def verify_frozen_files(control, protocol, endpoint):
    assert sha256(control/endpoint['path'])==endpoint['sha256'], 'Frozen DM4 source model hash differs'
    by_inode={}
    for spec in protocol['fixed_opponents']:
        for name,digest in spec['files'].items():
            path=control/spec['path']/name
            before=path.stat()
            key=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_uid)
            if key not in by_inode:
                by_inode[key]=sha256(path)
            after=path.stat()
            if (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_uid)!=key or by_inode[key]!=digest:
                raise ValueError('A frozen DM4 opponent file changed')
