"""DM5 prospective panel eligibility, hypothesis, league and fixed BO3 slots."""
from dm5_base import *
from dm5_local import controlled
from collections import Counter
import random
CANDIDATES=[
 ('learned/pb2-C-PPO-endpoint','Dragapult ex / Dudunsparce','PB2-C PPO, sibling of D, shared TR17-B ancestor'),
 ('learned/pb1-opponent-bc-endpoint','Clefairy TeraBox','PB1 opponent BC, earlier development opponent'),
 ('learned/pb1-native-candidate-6237e143-v2','Blaziken/Dragapult','PB1 development native policy, TR17-B ancestor reused with its original registered deck'),
 ('learned/tr17-a-endpoint','Hydrapple/Ogerpon','TR17-A Transformer sibling branch'),
 ('public/archaludon','Archaludon/Cinderace','Reviewed Masami Kobayashi rule, prior PB development opponent'),
 ('public/pb1-dhelmise-rule','Dhelmise/Banette','PB1 reviewed public rule, native entry validation required'),
 ('learned/ac1-A-coverage-endpoint','AC1 coverage','AC1-A'),('public/lucario','Lucario','public rule'),('public/alakazam','Alakazam','public rule')]
def canon(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def locked(name,doc):
    path=M/name
    if path.exists():check(load(path)==json.loads(json.dumps(doc)),'frozen drift '+name);return ref(path)
    return put(path,doc)
def tensors(f):
    import torch
    from ptcg_lab.framework_v2_training import semantic_digest
    x=torch.load(f,weights_only=True,map_location='cpu')
    check(isinstance(x,dict) and x,'weights')
    if 'state_dict' in x:x=x['state_dict']
    check(all(torch.is_tensor(v) and torch.isfinite(v).all().item() for v in x.values()),'complete finite tensor mapping '+str(f))
    return semantic_digest(x)
def checkdeck(folder):
    cards={x['cardId']:x for x in load(ROOT/'ptcg_lab/public_cg/metadata.json')['cards']}
    values=deck(folder/'deck.csv');q=[cards[i] for i in values]
    check(any(x['cardType']==0 and x['basic'] for x in q) and sum(x['aceSpec'] for x in q)<=1 and max(Counter(x['name'] for x in q if x['cardType']!=5).values())<=4,'illegal deck '+str(folder))
    return deck_hash(values)
def bindings():
    import torch
    torch.set_num_threads(1)
    old=load(D/'FROZEN_PROTOCOL.json');prior=load(D/'FROZEN_EVALUATION_SCHEDULE.json')
    catalog=load(E/'EXACT_OPPONENT_POLICY_BINDINGS.json')['opponents_by_exact_prefix']
    hashes={}
    for k,x in catalog.items():
        folder=ROOT/x['path']
        check(checkdeck(folder)==x['exact_deck_sha256'] and x['exact_deck_sha256'].startswith(k),'deck '+k)
        for n,v in x['files'].items():check(digest(folder/n)==v,k+' '+n)
        if x.get('model_sha256'):
            check(digest(folder/'model.pt')==x['model_sha256'],'weights')
            if x['model_sha256'] not in hashes:hashes[x['model_sha256']]=tensors(folder/'model.pt')
    for x in old['fixed_opponents']:
        pre=x['exact_deck_sha256'][:12]
        check(all(x[k]==catalog[pre][k] for k in ['id','kind','model_sha256','exact_deck_sha256','path','files']),'league A mismatch')
    for name in ['dm3-D1-top100-ppo-endpoint','dm4-D1-ppo-endpoint']:
        folder=DM4.parent/name;model=folder/'model.pt'
        check(digest(model)==load(folder/'spec.json')['model_sha256'] and checkdeck(folder)==D1,name)
        hashes[digest(model)]=tensors(model)
    parent=load(M/'PARENT_FULL_STATE_BINDING.json')
    check(hashes[MODEL]==parent['checks']['full_state'][-1]['components']['model'],'parent tensors')
    for r in parent['checks']['history']:hashes[r['ref']['sha256']]=r['semantic_sha256']
    panels={}
    for name in ('A','B'):
        panel={k:catalog[k] for k in sorted({t['opponent_prefix'] for t in prior[name]})}
        check(all(t['opponent']==panel[t['opponent_prefix']]['id'] for t in prior[name]),'opponent remap')
        panels[name]=panel
    check(set(x['exact_deck_sha256'] for x in panels['B'].values())==set(old['heldout_exact_sha256']),'B')
    return panels,hashes
def independent(seen):
    deps=[ref(ROOT/'ptcg_lab'/x) for x in ['public_agent.py','agents.py','tr17_memory_agent.py','tr17_rl_core.py','rl_agent.py','rl_core.py','isolated_policy.py','direct_hand_agent.py','public_cg/api.py','public_cg/metadata.json','evaluate.py']]
    candidates=[]
    for path,arch,source in CANDIDATES[:6]:
        folder=ROOT/'agents'/path;files=filemap(folder);d=checkdeck(folder)
        if path.startswith('learned/'):
            spec=load(folder/'spec.json')
            check(spec['model_sha256']==files['model.pt'] and spec['path']==folder.relative_to(ROOT).as_posix(),'C identity '+path)
            sem=tensors(folder/'model.pt')
            check(sem not in seen.values() and files['model.pt'] not in seen,'C overlaps fixed or history')
        else:
            spec=load(folder/'candidate-spec.json') if (folder/'candidate-spec.json').exists() else dict(id=folder.name,kind='public_rule',parameters={},path=folder.relative_to(ROOT).as_posix(),lineage='masamikobayashi_archaludon')
            sem=canon([files['main.py'],deps])
        check(all(prev['identity']!=sem for prev in candidates),'C duplicate tensors or rule')
        check('holdout' not in spec['path'].lower(),'no final pool')
        candidates.append(dict(id=spec['id'],spec={**spec,'exact_deck_sha256':d},identity=sem,archetype=arch,origin=source,model_sha256=spec.get('model_sha256'),main_sha256=files.get('main.py'),kind=spec['kind'],files=files,exact_deck_sha256=d,
          inference_dependencies=deps,dependency_signature=canon([files,deps]),reason='Original user priority, exact developer identity, no score consulted',training_overlap={'A':False,'B_fixed':False,'specialists_and_future_snapshots':'mandatory semantic and raw recheck'},prior_overlap='Possible shared games, ancestry, deck and runtime. Independence limited to DM5 opponent policy identities.'))
    return candidates
def probe(specs):
    from ptcg_lab.evaluate import load_official,play_series
    from ptcg_lab.direct_hand_agent import DirectHandOpponent
    folder=M/'entry_only'/('probe-'+str(time.time_ns()));folder.mkdir(parents=True)
    make=load_official(folder,suffix='-dm5check')
    reports=[]
    for i,j in [(0,1),(2,3),(4,5)]:
        cfg=dict(candidate=specs[i]['spec'],reference=specs[j]['spec'],policy_seed=574103+i,cell_id='C_entry_only',PF1_stream_replay=True,save_all_replays=True)
        n=49000000+i
        row=play_series(make,cfg,n,folder,candidate_factory=DirectHandOpponent,reference_factory=DirectHandOpponent)
        z={k:row[k] for k in ['statuses','error','policy_invalid_count','internal_random_fallback_count','identities']}
        z['series']=ref(folder/'results'/f'{n}.json')
        reports.append(z)
        check(row['statuses']==['DONE','DONE'] and not any(row[k] for k in ('error','policy_invalid_count','internal_random_fallback_count')),'entry only '+str(z)[:1150])
    return reports
def schedule(panels,C):
    old=load(D/'FROZEN_EVALUATION_SCHEDULE.json')
    plan={'native_seed_exposed':False,'A_counts':old['A_counts'],'A_total_Top30_appearances':old['A_total_Top30_appearances'],'bootstrap':20000,'seeds':'same within paired scheduling cell, independent BO3, + physical seat for policy','source':ref(D/'FROZEN_EVALUATION_SCHEDULE.json')}
    ids=set()
    def grid(name,players):
        tasks=[];offset=5*10**7+'GABCDE'.index(name)*100000
        for n,(key,other,arms,reps) in enumerate(players):
            for seat in (0,1):
                for i in range(reps):
                    for arm in arms:
                        uid=offset+2*len(tasks)+seat
                        check(uid not in ids,'duplicate slot');ids.add(uid)
                        tasks.append(dict(id=uid,panel=name,arm=arm,opponent=other,opponent_prefix=key,seat=seat,replicate=i,policy_seed=202612120000+offset+n*2000+seat*700+i))
        random.Random(2026121205+offset).shuffle(tasks)
        plan[name]=tasks
    grid('G',[(k,panels['A'][k]['id'],[arm],100) for k,arm in GROUPS.items()])
    for nm in 'AB':grid(nm,[(k,o['id'],ARMS,50) for k,o in panels[nm].items()])
    grid('C',[(row['id'],row['id'],ARMS,100) for row in C])
    grid('D',[(D1[:12],ARMS[0],ARMS[1:],500)])
    grid('E',[(D1[:12],ARMS[1],ARMS[2:],500)])
    check([len(plan[k]) for k in 'GABCDE']==[600,2400,1800,3600,2000,1000] and len(ids)==11400,'schedule')
    return plan
def freeze(s,h):
    check(h['status']=='freezing' and h['compiled_receipt'],'prerequisite')
    prereg=locked('PANEL_C_ELIGIBILITY.json',dict(priority=CANDIDATES,source='DM5 user section 6, first six in order with ordered substitutes only on proven incompatibility; pair first six against each other for entry only',final_pool=False,never_use_outcome=True))
    panels,seen=bindings()
    c=independent(seen)
    tests=probe(c)
    panel=locked('FROZEN_INDEPENDENT_POLICY_PANEL_C.json',dict(opponents=c,replacements=[],protected_test_pool_access=False,entrance_criteria=prereg,engineering_only=tests,prior_training_identities=seen))
    ab=locked('ORIGINAL_POLICY_PANELS_AB.json',panels)
    schedule_ref=locked('FROZEN_EVALUATION_SCHEDULE.json',schedule(panels,c))
    old=load(D/'FROZEN_PROTOCOL.json')
    weights={x['id']:round(x['weight']*100) for x in old['fixed_opponents']}
    check(list(weights.values())==[7,14,4,12,12,7,5,3,6,3,2],'order or weight')
    b=dict(zip(['DM4_D1','DM3_D1',*GROUPS.values(),*['dm3-v2-'+key for key in ('5f11d3b72fed','43e36f74babd','6237e143a5c3','d72a3e26a900','a70ee44f2826','6d5d118c8d17','cabd798b2c01')]],(10,5,12,12,8,8,5,4,4,3,2,2),strict=True))
    check(sum(weights.values())==sum(b.values())==75,'weights')
    params=dict(authority=h['authority'],binding_text=ref(M/'DIRECT_USER_INSTRUCTION.txt'),parent=h['parent'],frozen_C=panel,original_AB=ab,schedule=schedule_ref,
        hypothesis='B minus A equal-weight score on C; unique treatment is the entire league. Cross-check E. One training path per arm.',
        data=h['cohort'],compiled=h['compiled_receipt'],seed_BC=2026121205,BC=dict(actor_lr=3e-5,Adam='new per specialist',value_head=False,clip_norm=.5,passes=2,nonforced_batch=256,pass2_if_NLL_no_worse=True,enter_if_lower_than_initial_and_score_at_least=.45,otherwise='same exact deck original shared model in slot, same weight',reliability='no protocol violations, load and feature check pass',early_setup='first three own turns with principal attacker in play'),
        weights_pct={'A':weights,'B':b},self_weights=old['self_weights'],heldout_exact_sha256=old['heldout_exact_sha256'],PPO_settings=old['PPO_settings'],own_deck=D1,arm_order=ARMS[1:],start='independent exact DM4 v110, gen20, cursor3670; initial history v20..v110 identical, fresh counts, preserve Adam and RNG',
        stop='first complete update with BOTH >=3000 new complete BO3 and >=700000 unique successful epoch-one decisions, no interim selection',
        controls=dict(cpu_sampler=True,CUDA_FP32=True,TF32=False,AMP=False,first_ratio_max=1e-6,cold_max=5e-6,trigger=740,hard=800,points=2,net_train_ticket=28800,disk_floor_GiB=20,abort='nonfinite, illegal, health failure, duplicate, wrong identity, native error, or two consecutive KL exposure fractions below .5',raw_retention='full SHA256, server retained ACK with local catalogs and endpoints'),
        statistics=dict(method='independent arm/opponent/physical seat BO3 bootstrap 20000 percentile CI95, score W+.5D, strict W',seed=2026121255,primary='B-A on C, lower bound >0',other='secondary/exploratory',composite=[.30,.20,.50],tiebreak='gap <.003 then higher E then C then A',promotion='D >=.55 and lower >.50, C delta positive, A/B >=-.03 each, mole and pure mirror >=-.05 each, full reliability, else other then NOT_PROMOTED',sensitivity='2026-11-16 Top10 archive only',failure_sample='first 12 losses per low (<.55) or regressing (>=5pp) matchup balanced across seats, public views only'),Kaggle_uploads=0)
    h.update(protocol=locked('FROZEN_PROTOCOL.json',params),frozen_C=panel,original_AB=ab,schedule=schedule_ref,status='BC_staging')
    print(h['protocol'],[(v['id'],v['identity'][:12]) for v in c])
if __name__=='__main__':controlled('freeze','engineering',1800,.25,freeze)
