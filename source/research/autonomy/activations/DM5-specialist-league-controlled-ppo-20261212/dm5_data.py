"""Allowlist whole BO3 winners before opening individual source ZIP entries."""
from dm5_base import *
from dm5_local import controlled
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
OUT=M/'supervision'
def cohort(s,h):
    policy=load(verify(s['forward_phases']['DM4']['protocol']))
    held=set(policy['heldout_exact_sha256'])
    split=load(verify(policy['original_split']))['split']
    check([len(split[k]) for k in ('train','validation','unopened_test')]==[8075,1009,1009],'split')
    raw=CORPUS/'RANKED_TRAINING_CANDIDATES.json';meta=DM1/'META_INPUT_ROWS.json';sup=DM1/'TOP100_META_AND_DECKS.json'
    entries=load(meta);check(verify(entries['manifest'])==raw,'manifest')
    ranked={v['episode_id']:v for v in load(raw)['sources']}
    views={v['episode_id']:v for v in entries['rows']}
    pool=set(sum(split.values(),[]))
    check(len(pool)==10093 and set(views)==pool==set(ranked),'identity')
    full=load(sup)['all_exact_deck_support']
    targets={op['exact_deck_sha256'][:12]:op for op in policy['fixed_opponents'] if op['exact_deck_sha256'][:12] in GROUPS}
    for key,opp in targets.items():
        d=opp['exact_deck_sha256']
        check(full[d]['full'] and d not in held and deck_hash(entries['decks'][d])==deck_hash(deck(ROOT/opp['path']/'deck.csv'))==d and digest(ROOT/opp['path']/'model.pt')==SHARED,'source binding')
    groups={k:[] for k in GROUPS};counts={}
    for label in ('train','validation'):
        for eid in split[label]:
            view=views[eid];src=ranked[eid]
            if view['rewards'].count(1)!=1:continue
            seat=view['rewards'].index(1);d=view['decks'][seat];pre=d[:12]
            if pre not in GROUPS:continue
            check(d==targets[pre]['exact_deck_sha256'] and view['raw_sha256']==src['raw_sha256'] and src['normal_complete_BO3'] and src['all_source_actor_actions_checked_legal'],'winner '+str(eid))
            groups[pre].append(dict(episode_id=eid,partition=label,winner_seat=seat,winner_deck=d,raw_sha256=src['raw_sha256']))
    for k,v in groups.items():counts[k]=dict(Counter(i['partition'] for i in v))
    refs=[s['forward_phases'][i]['cohort'] for i in ('DM3','DM4')]
    inherited=[load(verify(x)) for x in refs]
    check(all(x['split']['sha256']==policy['original_split']['sha256'] for x in inherited),'inherited splits')
    check({x['episode_id'] for x in groups['6237e143a5c3']}=={x['episode_id'] for x in inherited[-1]['groups'] if x['winner_deck'].startswith('6237e143a5c3')},'S1 DM4 agreement')
    payload=dict(groups=groups,counts=counts,backing=refs,split=policy['original_split'],ranked_source=ref(raw),metadata=ref(meta),support=ref(sup),heldout_exact_sha256=sorted(held),test_replays_opened=0,unique_source_BO3=len(set(x['episode_id'] for v in groups.values() for x in v)),source_bindings=targets)
    file=M/'FROZEN_SPECIALIST_BC_COHORT.json'
    if file.exists():check(load(file)==payload,'cohort changed')
    else:put(file,payload)
    h['cohort']=ref(file);print(counts,flush=True)
    return payload
def initialize():
    import torch,dm3_compile_bc as original
    torch.set_num_threads(1);original.OUT=OUT
    original.BC_ORIGIN=ROOT/'agents/learned/dm3-opponent-pool-v2/dm3-v2-6237e143a5c3'
    original.initialize()
def one(item):
    import dm3_compile_bc as original
    return original.compile_one(item)
def compile_all(s,h):
    data=cohort(s,h)
    refs=data['source_bindings']
    for dep in ('ptcg/rl/encoder.py','ptcg/rl/cards.py','data/embed_pca.npz','data/lingering_effects.json'):
        check(len({digest(ROOT/x['path']/dep) for x in refs.values()})==1,dep)
    ranked={x['episode_id']:x for x in load(verify(data['ranked_source']))['sources']}
    for name in ('groups','arrays'):(OUT/name).mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=min(8,os.cpu_count() or 1),initializer=initialize) as pool:
        for key,rows in data['groups'].items():
            folder=OUT/key;folder.mkdir(exist_ok=True)
            delivered={};sets=defaultdict(list);stats=defaultdict(Counter)
            for i,record in enumerate(pool.map(one,[(g,ranked[g['episode_id']]) for g in rows]),1):
                check(record['selected']==rows[i-1] and record['all_source_actions_validated'],'winner')
                label=record['selected']['partition'];games=[]
                for g in record['games']:
                    item=g['arrays'];remote='inputs/dm4-supervision/'+item['sha256']+'.npz'
                    delivered[item['sha256']]=dict(remote_path=remote,local_path=item['path'],sha256=item['sha256'],bytes=item['bytes'])
                    games.append({**g,'arrays':dict(item,path=remote)})
                    stats[label].update(bytes=item['bytes'],actor_games=1,nonforced=g['metadata']['nonforced'])
                sets[label].append(dict(episode_id=record['episode_id'],games=games))
                if i%50==0:save(folder/'PROGRESS.json',dict(at=utcnow(),n=i,planned=len(rows)))
            check({k:len(v) for k,v in sets.items()}==data['counts'][key],'coverage')
            dataset=dict(schema='dm5_specialist_v1',cohort=h['cohort'],heldout_exact_sha256=data['heldout_exact_sha256'],train_groups=sets['train'],validation_groups=sets['validation'],counts=data['counts'][key],totals=dict(stats),test_replays_opened=0,PPO_credit=0)
            for name,blob in [('DATASET.json',dataset),('SOURCES.json',list(delivered.values()))]:
                path=folder/name
                if path.exists():check(load(path)==blob,'compilation changed')
                else:put(path,blob)
            h.setdefault('compiled',{})[key]=dict(dataset=ref(folder/'DATASET.json'),sources=ref(folder/'SOURCES.json'),totals=dict(stats),verified_source_count=len(rows))
            print(key,stats,flush=True)
    h['compiled_receipt']=put(OUT/'COMPLETE.json',h['compiled'])
if __name__=='__main__':controlled('compile','engineering',5400,3,compile_all)
