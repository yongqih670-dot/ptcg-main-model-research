"""Generate private DM5 run modules. The DM4 math and optimizer functions are unchanged."""
from dm5_remote import *
def prepare(p,h,branch):
    origin=load(verify(h['parent']));previous=load(R/'DM4_PPO_RESULT.json')
    cfg=p['protocol']
    leagues={k:load(verify(h['leagues'][k])) for k in 'AB'}
    priors=origin['checks'];seed=priors['full_state'][-1]
    check(origin['points'][-1]['sha256']==CHECK and previous['latest_recovery_point']==origin['points'][-1] and previous['history_models']==[q['ref'] for q in priors['history']],'parent chain')
    deps={k:v for k,v in cfg['fixed_opponents'][0]['files'].items() if k not in ('spec.json','model.pt')}
    check(all(digest(DM4/k)==v for k,v in deps.items()),'D1 immutable dependencies')
    p.update(bundle_path='agents/learned/dm5-parent',bundle_dependencies=deps,parent_model_sha256=MODEL,
             parent_point=origin['points'][-1],parent_full_state_semantic_SHA256=seed['raw'],parent_semantic=seed['components'],
             parent_sampler=priors['sampler'],initial_snapshots=previous['history_models'],own_deck=D1,deck_file=deps['deck.csv'],
             new_BO3_goal=3000,new_effective_unique_goal=700000,scientific_start_model_SHA256=MODEL,
             snapshot_origin=dict(kind='zone_memory_rl',exact_deck_sha256=D1,model_extensions=p['model_extensions'],feature_schema='zone-gru-v2-public1431-v1'),
             league_files=h['leagues'],history_semantics=[x['semantic_sha256'] for x in priors['history']])
    if branch=='eng':
        merged={}
        for league in leagues.values():
            for item in league['fixed_opponents']:
                clean={k:v for k,v in item.items() if k!='weight'}
                check(clean==merged.setdefault(item['id'],clean),'same ID different input')
        cfg.update(fixed_opponents=[dict(row,weight=.75/len(merged)) for row in merged.values()],engineering_probe=True)
        p['new_fixed_mounts']=leagues['B']['new_fixed_mounts']
    else:
        acceptance=load(verify(h['engineering_acceptance']))
        check(acceptance['passed'] and acceptance['scientific_credit']==0 and acceptance['bindings']['leagues']==h['leagues'],'real union acceptance')
        p['accepted_engineering_run']=acceptance['run']
        cfg['fixed_opponents']=leagues[branch]['fixed_opponents']
        p['new_fixed_mounts']=leagues[branch]['new_fixed_mounts']
        check(len(cfg['fixed_opponents'])==(11 if branch=='A' else 12) and abs(sum(x['weight'] for x in cfg['fixed_opponents'])-.75)<1e-10,'mass')
        check(not (branch=='B' and 'A' not in h['finished']),'branch lock')
    p['fixed_semantics']={sha:sem for v in leagues.values() for sha,sem in v['semantic_identities'].items()}
    check(all(spec['model_sha256'] in p['fixed_semantics'] and spec['exact_deck_sha256'] not in cfg['heldout_exact_sha256'] for spec in cfg['fixed_opponents']),'undeclared policy')
    p['protocol_signature']=hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()).hexdigest()

PARENT=r"""
def load_parent(config, model, optimizer):
    from .dm4_checkpoint import verified
    root=Path(config['root']);control=Path(config['control']);job=Path(config['job'])
    source=inside(root,root/'jobs'/config['science_parent_run'])
    point=config['parent_point']
    receipt=read_json(source/'DM4_RETAINED_ARCHIVE.json')
    if point not in receipt['objects'] or point!=read_json(source/'DM4_OBJECT_INDEX.json')['recovery_points'][-1]:
        raise ValueError('Not the latest ACKed original DM4 state')
    raw=load_checkpoint(source,point);parent=raw['state'];wanted=raw['semantic_sha256']
    components={k:semantic_digest(raw[k]) for k in ('model','optimizer','rng','state')}
    if (wanted!=config['parent_full_state_semantic_SHA256'] or components!=config['parent_semantic']
        or semantic_digest(model.state_dict())!=components['model'] or raw['run_id']!=source.name
        or raw['generation']!=20 or parent['version']!=110 or parent['cursor']!=3670 or parent['unique']!=766713
        or parent['complete_BO3']!=3003 or parent['pending_objects'] or parent['partial'] is not None
        or parent['gpu_behavior_logp'] is not None or len(parent['updates'])!=90 or not raw['optimizer']['state']):
        raise ValueError('Original DM4 full v110 model, sampler or optimizer mismatch')
    restored_history=parent['history']
    if len(restored_history)!=91 or [{'kind':'snapshot',**x['model']} for x in restored_history]!=config['initial_snapshots']:
        raise ValueError('Initial history lost')
    for i,item in enumerate(restored_history):
        file=verified(job,item['model'])
        if (item['version']!=20+i or file!=control/item['actor']['path']/'model.pt'
                or sha256(file.parent/'deck.csv')!=config['deck_file'] or item['actor']['model_sha256']!=item['model']['sha256']):
            raise ValueError('Historical model binding changed')
        if config['engineering_only'] and semantic_digest(torch.load(file,map_location='cpu',weights_only=True))!=config['history_semantics'][i]:
            raise ValueError('History tensor mismatch')
    restore(model,optimizer,raw)
    rng=np.random.default_rng()
    rng.bit_generator.state=parent['sample_rng']
    if (semantic_digest(rng.bit_generator.state)!=config['parent_sampler']['sample_rng']
            or semantic_digest(parent['legacy_sampler_rng'])!=config['parent_sampler']['legacy_sampler_rng']):
        raise ValueError('Sampler restore')
    return {'version':110,'cursor':3670,'unique':0,'complete_BO3':0,'pending_objects':[],
            'partial':None,'gpu_behavior_logp':None,'updates':[],'history':restored_history,
            'opponents':{},'seat_counts':{},'sample_rng':rng.bit_generator.state,'branch':config['dm5_branch'],
            'lineage':{'version':110,'next_series_id':3670,'unique':766713,'complete_BO3':3003,'source':source.name,'point':point},
            'restored_parent_state_semantic_sha256':wanted,'legacy_sampler_rng':parent['legacy_sampler_rng'],
            'protocol_signature':config['protocol_signature'],'minibatch_reductions':[]},rng


def freeze(job, control, config, model, state):
    from .dm4_checkpoint import verified
    if state['branch']!=config['dm5_branch'] or state['version']!=110+len(state['updates']):
        raise ValueError('Branch identity or version mismatch')
    if state['version']==110:
        if state['history'][-1]['version']!=110 or state['complete_BO3'] or state['unique'] or state['cursor']!=3670:
            raise ValueError('Initial cursor was not reset')
        return verified(job,state['history'][-1]['model'])
    if state['history'][-1]['version']+1!=state['version']:raise ValueError('Refreezing a learner version')
    destination=control/'dm5-snapshots'/state['branch']/f"v{state['version']:05d}"
    destination.mkdir(parents=True,exist_ok=False)
    model_file=destination/'model.pt'
    atomic_torch_save(model_file,{k:v.detach().cpu() for k,v in model.state_dict().items()},replace=False)
    deck=control/config['bundle_path']/'deck.csv'
    os.link(deck,destination/'deck.csv')
    digest=sha256(model_file)
    actor={**config['snapshot_origin'],'id':f"DM5-{state['branch']}-self-v{state['version']:05d}",
           'path':destination.relative_to(control).as_posix(),'model_sha256':digest,
           'files':{'model.pt':digest,'deck.csv':config['deck_file']}}
    state['history'].append({'actor':actor,'model':descriptor(job,model_file),'version':state['version']})
    return model_file


def check_fresh_inputs(job,control,config,state):
    from .dm4_checkpoint import verified
    import hashlib
    if state['unique'] or state['complete_BO3'] or state['cursor']!=3670 or state['version']!=110:
        raise ValueError('Wrong DM5 fresh phase accounting')
    dm4_sampler.verify_frozen_files(control,config['protocol'],config['endpoint_model'])
    observed={}
    for spec in config['protocol']['fixed_opponents']:
        folder=control/spec['path']
        model,features=load_actor(folder,spec['model_sha256'],spec['model_extensions'],'cpu')
        sem=semantic_digest(model.state_dict())
        if sem!=config['fixed_semantics'][spec['model_sha256']]:raise ValueError('Fixed semantic mismatch')
        deck=sorted(map(int,(folder/'deck.csv').read_text(encoding='utf-8-sig').split()))
        if len(deck)!=60 or hashlib.sha256(json.dumps(deck,separators=(',',':')).encode()).hexdigest()!=spec['exact_deck_sha256']:
            raise ValueError('Wrong opponent deck')
        observed[spec['id']]={'model':spec['model_sha256'],'tensor':sem,'deck':spec['exact_deck_sha256'],'path':spec['path']}
        del model,features
    return {'initial_unique':0,'initial_BO3':0,'version':110,'cursor':3670,'fixed_loaded':observed,
            'history_count':len(state['history']),'leagues':config['league_files'],'branch':state['branch'],
            'sampler_sha':config['parent_sampler'],'DM4_components':config['parent_semantic']}


"""
def train(t):
    t=t[:t.index('def load_parent(')]+PARENT+t[t.index('def optimize('):]
    t=replace(t,'observed=time.time()-started>=900','window_elapsed=time.time()-started>=900')
    t=replace(t,'if observed and (rate<150','if window_elapsed and (rate<150')
    t=replace(t,"    if state['partial'] is None:", """    if (not decisions or {d['policy_version'] for d in decisions}!={str(state['version'])}
            or {d['decision_namespace'] for d in decisions}!={'DM5/'+state['branch']}):
        raise ValueError('Rollout learner version or arm mismatch')
    if state['partial'] is None:""")
    t=replace(t,"            partial['minibatch']=max(smaller)","""            state['minibatch_reductions'].append(dict(version=state['version'],offset=partial['offset'],old=partial['minibatch'],new=max(smaller),cause='cuda_oom'))
            partial['minibatch']=max(smaller)""")
    t=replace(t,"    state['version']+=1","""    row.update(branch=state['branch'],until_cursor=state['cursor'],start_cursor=state['updates'][-1]['until_cursor'] if state['updates'] else 3670,
               decision_digest=cursor.identity(decisions),minibatch=partial['minibatch'])
    if (row['series_ids']!=sorted(set(row['series_ids'])) or min(row['series_ids'])<row['start_cursor']
        or max(row['series_ids'])>=row['until_cursor'] or state['cursor']!=3670+state['complete_BO3']):
        raise ValueError('Duplicate series, cursor or stage counter')
    state['version']+=1""")
    t=replace(t,"    for snapshot in state['history']:\n        verified(Path(config['job']), snapshot['model'])","""    for snapshot in state['history']:
        path=Path(config['job'])/snapshot['model']['path']
        before=path.stat()
        key=(path,before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)
        if _hash_cache.get(key)!=snapshot['model']['sha256']:
            verified(Path(config['job']),snapshot['model'])
            _hash_cache[key]=snapshot['model']['sha256']
        if sha256(path.parent/'deck.csv')!=config['deck_file']:raise ValueError('Snapshot deck changed')
_hash_cache={}""")
    t=replace(t,"    atomic_json(job/'DM4_ORIGINAL_RESTORE.json',{'at':utcnow(),'version':20,'effective_unique':164010,","""    saved=rng_state()
    bindings=check_fresh_inputs(job,control,config,state)
    from .tr17_rl_core import restore_rng
    restore_rng(saved)
    if semantic_digest(saved)!=semantic_digest(rng_state()):raise ValueError('Preflight mutated RNG')
    atomic_json(job/'DM4_ORIGINAL_RESTORE.json',{'at':utcnow(),'version':110,'effective_unique':766713,'new_unique':0,'new_BO3':0,""")
    t=replace(t,"'source':config['parent_source']","'source':config['science_parent_run']")
    t=replace(t,"    journal.entries.append({'kind':'snapshot',**state['history'][-1]['model']})\n    journal.save", "    journal.entries.extend(config['initial_snapshots'])\n    journal.save")
    t=replace(t,'    started=time.time();completed=[];pending=[];cold_source=None',"""    guard.idle_callback=lambda:journal.save(model,optimizer,state) if journal.due(35) else None
    started=time.time();completed=[];pending=[];cold_source=None
    observed=set()""")
    t=replace(t,"                        completed.append(row['completed_unix'])","""                        observed.add((row['slot'],row['opponent'],row['opponent_model'],row['opponent_deck']))
                        completed.append(row['completed_unix'])""")
    t=replace(t,"    report.update(status='accepted'", """    seen={x[1] for x in observed if x[0]=='fixed'}
    if (seen!=set(bindings['fixed_loaded']) or not {'latest_self','history_self'}<={x[0] for x in observed}
        or not all(x['branch']=='eng' for x in state['updates']) or state['unique']!=sum(update_decisions(x) for x in state['updates'])
        or any(x['sampler_learner']['first_batch_ratio_max_abs']>1e-6 for x in state['updates'])):
        raise ValueError('Missing observed independent engineering bindings')
    bindings.update(verified=True,observed=sorted(observed),cold_cursor=cold_result,scientific_credit=0)
    atomic_json(job/'DM5_BINDINGS.json',bindings)
    report.update(status='accepted'""")
    t=replace(t,"    verification=Journal(job,config,lambda:None)", """    if (state['branch']!='eng' or state['protocol_signature']!=config['protocol_signature'] or state['version']!=111
        or state['complete_BO3']!=state['cursor']-3670 or state['unique']!=update_decisions(state['updates'][0])
        or len(state['history'])!=92 or not state['pending_objects']):raise ValueError('Segment counters did not survive cold reload')
    restored_rng=np.random.default_rng()
    restored_rng.bit_generator.state=state['sample_rng']
    if semantic_digest(restored_rng.bit_generator.state)!=semantic_digest(state['sample_rng']):raise ValueError('Cannot resume sampler')
    verify_models(Path(config['control']),config,state)
    verification=Journal(job,config,lambda:None)""")
    t=replace(t,"'same_original_complete_BO3':exact_cursor","""'same_original_complete_BO3':exact_cursor,'segment_semantics':True,'state_unique':raw['state']['unique'],'repeated_version':result['version'],'branch':state['branch']""")
    return t

def delta(n,t):
    from dm5_runtime_delta import sampler,checkpoint,science
    fn={'fast_train':train,'sampler':sampler,'checkpoint':checkpoint,'science_ppo':science}.get(n)
    return fn(t) if fn else t
