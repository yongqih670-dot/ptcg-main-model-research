"""Sealed endpoint exports and the pre-registered league substitution rules."""
from dm5_freeze import *
POOL=ROOT/'agents/learned/dm5-specialist-pool-v1'
EXPERIMENTS={'A':DM4.parent/'dm5-A-original-ppo-endpoint','B':DM4.parent/'dm5-B-specialist-ppo-endpoint'}
def panel_ids(h):
    rows=load(verify(h['frozen_C']))['opponents']
    return set(r['model_sha256'] for r in rows if r['model_sha256']),set(r['identity'] for r in rows)
def bind(spec):
    folder=ROOT/spec['path']
    for k,v in spec['files'].items():check(digest(folder/k)==v,'changed policy dependency '+k)
    check(deck_hash(deck(folder/'deck.csv'))==spec['exact_deck_sha256'],'deck')
    if spec.get('model_sha256'):check(digest(folder/'model.pt')==spec['model_sha256'],'actor')
    return spec
def export(s,h,key):
    import torch
    torch.set_num_threads(1)
    training=h['finished'][key];rid=training['run'];data=load(verify(training['result']))
    receipt=load(verify(training['archive']))
    check(data['complete'] and receipt['file_and_full_SHA256_verified'],'must be terminal')
    if key in GROUPS:
        ident=GROUPS[key]
        before=DM4.parent/'dm3-opponent-pool-v2'/('dm3-v2-'+key)
        path=POOL/ident;entry=data['selected_endpoint']
        n=data['selected_pass'];source=entry['run_id']
        specific=dict(stage_effective_unique=0,stage_PPO_updates=0,BC_pass=n,checkpoint_version=sum(v['positive_optimizer_steps'] for v in data['passes'][:n]),parent_model_sha256=SHARED,
            lineage={'stage':'specialist BC','source':ref(before/'spec.json'),'PPO_credit':0,'BC_result':training['result']})
        check(digest(before/'model.pt')==SHARED and data['branch']==key and data['fresh_Adam_initial'],'BC initial')
    else:
        path=EXPERIMENTS[key];before=DM4;entry=data['endpoint'];source=rid;ident=ARMS[1 if key=='A' else 2]
        proof=ROOT/'runs'/rid/'remote-results/DM5_FINAL_COLD.json'
        final=load(proof);raw,tensor=panel_ids(h)
        check(final['passed'] and final['branch']==key and final['parent_run']==RUN and final['checkpoint']==data['latest_recovery_point'],'cold checkpoint')
        check(all(r['sha256'] not in raw and r['semantic'] not in tensor for r in final['history']),'C policy contaminated')
        version=data['latest_recovery_point']['version'];unique=data['new_effective_unique']
        check(version==110+data['updates'] and unique>=700000 and data['new_complete_BO3']>=3000,'PPO amount')
        specific=dict(stage_effective_unique=unique,stage_PPO_updates=data['updates'],checkpoint_version=version,
          stage_BO3=data['new_complete_BO3'],parent_model_sha256=MODEL,parent_run=RUN,
          lineage={'DM4':load(verify(h['parent']))['lineage'],'full_parent':h['parent'],'branch':key,
                   'all_training_segments':h['by_branch'][key],'PPO_result':training['result'],'cold':ref(proof),'BC_input_to_learner':False})
    original=load(before/'spec.json')
    model=ROOT/'runs'/source/'archive'/entry['path']
    check(digest(model)==entry['sha256'] and model.stat().st_size==entry['bytes'],'endpoint bytes')
    source_archive=load(ROOT/'runs'/source/'remote-results/DM4_RETAINED_ARCHIVE.json')
    check(any(e['path']==entry['path'] and e['sha256']==entry['sha256'] for e in source_archive['objects']),'retained original')
    sem=tensors(model);raw,tensor=panel_ids(h)
    check(sem not in tensor and entry['sha256'] not in raw,'independent panel identity')
    if key not in GROUPS:check(final['history'][-1]['semantic']==sem,'exported final is cold model')
    new=not path.exists()
    if new:path.mkdir(parents=True)
    imported={'model.pt':model,'deck.csv':before/'deck.csv'}
    for directory in ['ptcg','data']:
        for f in (before/directory).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':imported[f.relative_to(before).as_posix()]=f
    files={}
    for rel,src in imported.items():
        dst=path/rel
        if not dst.exists():
            dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        files[rel]=digest(src)
        check(digest(dst)==files[rel],'export conflict '+rel)
    exact=checkdeck(path)
    check(exact.startswith(key) if key in GROUPS else exact==D1,'real deck')
    spec={k:original[k] for k in ('kind','model_extensions','feature_schema','parameters','TR17_arm') if k in original}
    spec.update(id=ident,path=path.relative_to(ROOT).as_posix(),model_sha256=entry['sha256'],exact_deck_sha256=exact,model_semantic_sha256=sem,
        files=files,pure_actor=True,training_run_id=rid,training_config_sha256=digest(ROOT/'runs'/rid/'remote-results/DM4_CONFIG.json'),
        source_weight_run=source,archive=training['archive'],source_object=entry,**specific)
    if not (path/'spec.json').exists():put(path/'spec.json',spec)
    check(load(path/'spec.json')==spec,'conflicting spec')
    if key not in h.setdefault('exports',{}):
        h['exports'][key]=ref(path/'spec.json')
        s['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in path.rglob('*') if f.is_file())/GIB
    return bind(spec)
def specialists(s,h):
    import numpy as np
    result={}
    for key,name in GROUPS.items():
        spec=export(s,h,key)
        result_ref=h['finished'][key]['result'];doc=load(verify(result_ref));v=doc['validation'];selected=doc['selected_pass']
        nll=[row['validation_joint_action_NLL'] for row in [doc['initial_validation'],*v]]
        check(np.isfinite(nll).all() and selected==(2 if nll[2]<=nll[1] else 1),'NLL selection')
        totals=h['compiled'][key]['totals'];expected=totals['train'];valid=totals['validation']
        count=load(verify(h['cohort']))['counts'][key]
        for item in doc['passes']:
            check(item['nonforced_exposures']==expected['nonforced'] and item['complete_actor_games']==expected['actor_games'] and item['complete_training_BO3']==count['train'],'one whole pass')
        check(all(row['validation_nonforced_decisions']==valid['nonforced'] and row['validation_complete_actor_games']==valid['actor_games'] for row in [doc['initial_validation'],*v]),'validation')
        costs=[load(ROOT/'runs'/rid/'ACCOUNTING.json') for rid in h['by_branch'][key]]
        seconds=sum(x['GPU_seconds'] for x in costs)
        grads=doc['grad_norm'];check(len(grads)==doc['steps'] and np.isfinite(grads).all(),'gradient health')
        result[key]=dict(name=name,train_validation_BO3=count,corpus=totals,NLL=nll,selected_pass=selected,improved=nll[selected]<nll[0],
          passes=doc['passes'],steps=doc['steps'],gradient_max=max(grads),gradient_mean=float(np.mean(grads)),GPU_seconds=seconds,
          GPU_peak_bytes=doc['GPU_peak_bytes'],whole_job_nonforced_train_exposures_s=2*expected['nonforced']/seconds,
          model_sha256=spec['model_sha256'],semantic=spec['model_semantic_sha256'],spec=h['exports'][key],passes_proof=result_ref,independent_value_unchanged=doc['unchanged_value_head'],
          all_models=[e for cost in costs if cost['retained'] for e in load(ROOT/'runs'/cost['run_id']/'remote-results/DM4_RETAINED_ARCHIVE.json')['objects'] if e['kind']=='BC_endpoint'])
    check(len({x['semantic'] for x in result.values()})==3,'specialist collision')
    h['BC_report']=locked('SPECIALIST_BC_REPORT.json',result)
    return {k:load(verify(h['exports'][k])) for k in GROUPS}
def leagues(h):
    old=load(R/'DM4_CONFIG.json')
    protocol=load(verify(h['protocol']));gate=load(verify(h['admission']))
    fixed=old['protocol']['fixed_opponents']
    check(all(all(b[k]==v for k,v in a.items()) for a,b in zip(fixed,load(D/'FROZEN_PROTOCOL.json')['fixed_opponents'],strict=True)),'A exact origin')
    menu={item['id']:item for item in fixed}
    for item in fixed:bind(item)
    raw,semantic=panel_ids(h);deny=set(protocol['heldout_exact_sha256'])
    h['leagues']={}
    for branch in ['A','B']:
        items=[];mounts=[];identities={};substitutions={}
        if branch=='A':items=copy.deepcopy(fixed)
        else:
            ids=['DM4_D1','DM3_D1',*GROUPS.values(),*['dm3-v2-'+key for key in ('5f11d3b72fed','43e36f74babd','6237e143a5c3','d72a3e26a900','a70ee44f2826','6d5d118c8d17','cabd798b2c01')]]
            for ident in ids:
                if ident in menu:item=copy.deepcopy(menu[ident])
                elif ident in GROUPS.values():
                    k=next(k for k,n in GROUPS.items() if n==ident)
                    item=copy.deepcopy(menu['dm3-v2-'+k])
                    if not gate[k]['admit']:substitutions[ident]=item['id']
                    else:
                        spec=bind(load(verify(h['exports'][k])))
                        remote=dict(run_id=spec['source_weight_run'],path=spec['source_object']['path'])
                        new='agents/learned/dm5-fixed/'+ident
                        mounts.append(dict(path=new,files=spec['files'],remote_object=remote,dependencies=item['path']))
                        item.update(path=new,files=spec['files'],model_sha256=spec['model_sha256'])
                else:
                    base=DM4 if ident=='DM4_D1' else DM4.parent/'dm3-D1-top100-ppo-endpoint'
                    spec=load(base/'spec.json')
                    remote=(dict(run_id=RUN,path='dm4-objects/model.pt') if ident=='DM4_D1' else dict(run_id=old['parent_source']['run_id'],path='model.pt'))
                    item=copy.deepcopy(fixed[0])
                    new='agents/learned/dm5-fixed/'+ident
                    files={n:v for n,v in filemap(base).items() if n!='spec.json'}
                    check(files['model.pt']==spec['model_sha256'] and deck_hash(deck(base/'deck.csv'))==D1,'fixed former endpoint')
                    mounts.append(dict(path=new,files=files,remote_object=remote,dependencies='agents/learned/dm5-parent'))
                    item.update(path=new,files=files,model_sha256=spec['model_sha256'])
                item.update(id=ident,weight=protocol['weights_pct'][branch][ident]/100)
                items.append(item)
        for x in items:
            check(x['exact_deck_sha256'] not in deny and x['model_sha256'] not in raw and x['files']['model.pt']==x['model_sha256'],'fixed overlap')
            check(protocol['weights_pct'][branch][x['id']]==round(100*x['weight']),'actual league slot')
            if x['model_sha256'] not in identities:
                if x['id'] in GROUPS.values() and x['id'] not in substitutions:
                    f=POOL/x['id']/'model.pt'
                elif x['id'] in ['DM4_D1','DM3_D1']:
                    f=(DM4 if x['id']=='DM4_D1' else DM4.parent/'dm3-D1-top100-ppo-endpoint')/'model.pt'
                else:f=ROOT/x['path']/'model.pt'
                check(digest(f)==x['model_sha256'],'cross identity');identities[x['model_sha256']]=tensors(f)
            check(identities[x['model_sha256']] not in semantic,'C tensor identity')
        total=sum(x['weight'] for x in items)+sum(protocol['self_weights'].values())
        check(abs(total-1)<1e-10,'league weight')
        h['leagues'][branch]=locked('TRAIN_LEAGUE_'+branch+'.json',dict(branch=branch,weight_sum=round(total,10),protocol=h['protocol'],
            fixed_opponents=items,self_weights=protocol['self_weights'],new_fixed_mounts=mounts,semantic_identities=identities,slot_substitutions=substitutions,
            no_fixed_C_policy_overlap=True,no_panel_B_training_deck=True,history_v20_v110=h['parent']))
    h['status']='engineering_ready'
