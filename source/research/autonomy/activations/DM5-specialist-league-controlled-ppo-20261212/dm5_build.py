"""Isolated, audited deltas applied to DM4's immutable driver sources for DM5."""
from dm5_remote import *
def source(name):
    x=CODE/('dm4_'+name+'.py')
    frozen=load(M/'ACTIVATION.json')['protected_original_files'][x.relative_to(ROOT).as_posix()]
    verify(frozen)
    return x.read_text('utf-8')
def bc():
    t=replace(source('fast_bc'),'dm4_winner_dragapult_BC_v1','dm5_specialist_v1')
    t=replace(t,"or any(g['metadata']['exact_deck_sha256'] in holdout", "or any(g['metadata']['exact_deck_sha256']!=config['specialist_deck'] or g['metadata']['exact_deck_sha256'] in holdout")
    t=replace(t,'    optimizer=actor_optimizer(model)',"""    optimizer=actor_optimizer(model)
    if optimizer.state or len(optimizer.param_groups)!=1:raise ValueError('Fresh BC optimizer required')
    import hashlib
    ids=sorted(map(int,(bundle/'deck.csv').read_text(encoding='utf-8-sig').split()))
    import json
    if len(ids)!=60 or hashlib.sha256(json.dumps(ids,separators=(',',':')).encode()).hexdigest()!=config['specialist_deck']:raise ValueError('Specialist deck')
    from .framework_v2_training import semantic_digest
    def critic():
        return semantic_digest({n:v for n,v in model.named_parameters() if value_parameter(n)})
    initial_value=critic()""")
    t=replace(t,"'BC_exposure_by_pass':[]","'grad_norm':[],'branch':config['dm5_branch'],'BC_exposure_by_pass':[]")
    t=replace(t,'    def game(record):',"""    if state['branch']!=config['dm5_branch']:raise ValueError('Mixed BC state')
    guard.idle_callback=lambda:journal.save(model,optimizer,state) if journal.due(40) else None
    def game(record):""")
    t=replace(t,'                state[\'version\']+=1',"""                state['grad_norm'].append(metrics['gradient_norm_before_clip'])
                state['version']+=1""")
    t=replace(t,"    number=selected_pass(state['BC_validation'])","""    if critic()!=initial_value:raise RuntimeError('Independent value head was updated')
    journal.save(model,optimizer,state)
    number=selected_pass(state['BC_validation'])""")
    t=replace(t,"'selected_endpoint':state['BC_pass_exports'][number-1]", """'selected_endpoint':state['BC_pass_exports'][number-1],
                'fresh_Adam_initial':True,'unchanged_value_head':initial_value,'GPU_peak_bytes':torch.cuda.max_memory_allocated(),
                'branch':state['branch'],'grad_norm':state['grad_norm'],'steps':state['version'],'elapsed':time.time()-config['started_unix']""")
    return t
def sampler():
    t=source('sampler')
    t=replace(t,"'fixed_models':{}", "'branch':config['dm5_branch'],'fixed_models':{}")
    t=replace(t,"    if task['snapshot_opponent']:", """    import hashlib
    entry=w['control']/spec['path']
    key=(spec['model_sha256'],spec['exact_deck_sha256'],spec['path'],spec['kind'],
         hashlib.sha256(json.dumps([spec.get('model_extensions'),spec.get('feature_schema'),spec.get('files')],sort_keys=True).encode()).hexdigest())
    if hashlib.sha256(json.dumps(sorted(other.deck),separators=(',',':')).encode()).hexdigest()!=spec['exact_deck_sha256']:raise ValueError('Deck cache binding')
    if task['snapshot_opponent']:""")
    t=replace(t,"        key = spec['model_sha256']","        key = (w['branch'],)+key")
    t=replace(t,"spec['model_sha256'] in w['fixed_models']","key in w['fixed_models']")
    t=replace(t,"w['fixed_models'][spec['model_sha256']]","w['fixed_models'][key]")
    t=replace(t,"decision['decision_namespace']='DM4'","decision['decision_namespace']='DM5/'+w['branch']")
    t=replace(t,"row.update(opponent=spec['id']","row.update(branch=w['branch'],opponent_model=spec['model_sha256'],opponent_deck=spec['exact_deck_sha256'],opponent=spec['id']")
    return t
def build(folder,kind):
    folder.mkdir(exist_ok=False)
    files={}
    for n in ['checkpoint','fast_math','fast_model','fast_train','io','sampler','server_runtime']+({'BC':['fast_bc'],'PPO':['science_ppo']}.get(kind,[])):
        text=source(n)
        if kind=='BC':
            if n=='fast_bc':text=bc()
        else:
            from dm5_ppo_delta import delta
            text=delta(n,sampler() if n=='sampler' else text)
        name='dm4_'+n+'.py'
        compile(text,name,'exec');(folder/name).write_bytes(text.encode())
        files[name]=digest(folder/name)
    (folder/'capsule.py').write_bytes(capsule().encode())
    return files,digest(folder/'capsule.py')
