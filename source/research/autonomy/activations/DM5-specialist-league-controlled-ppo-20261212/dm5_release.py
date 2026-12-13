"""Offline only. Verify the uploaded incumbent, then separately verify the selected final candidate."""
from dm5_eval import *
import tempfile,importlib.util
def incumbent(s,h):
    import torch
    from dm2_release_validate import validate_action
    torch.set_num_threads(1)
    from dm4_release_validate import pick_replays
    prior=module(REL/'package.py')
    sub=load(REL/'KAGGLE_SUBMISSION_RECEIPT.json')
    archive=verify(sub['archive']);files,manifest=prior.verified_member_map(archive)
    existing=load(REL/'PACKAGE_PARITY.json')
    check(sub['submission_id']==59733136 and existing['archive']==sub['archive'] and existing['exact'] and existing['unique_complete_replays']==30,'DM4 anchor')
    check(existing['exact_D1']==D1 and existing['package_model_sha256']==MODEL and not manifest['energy_rule_enabled'] and files['bundle/model.pt']==(DM4/'model.pt').read_bytes() and files['deck.csv']==(DM4/'deck.csv').read_bytes(),'incumbent bytes')
    actor_spec=bind(load(DM4/'spec.json'))
    spec=json.loads(files['agent-spec.json']);check(all(spec[k]==actor_spec[k] for k in ('model_sha256','kind','model_extensions','exact_deck_sha256','parameters')),'incumbent policy')
    proofs={v['task']['id']:v for v in existing['full_replays']}
    cache={};rechecked=[]
    for r in pick_replays(ARMS[0]):
        t=r['task'];seat=t['seat'];target=proofs[t['id']]
        check(r['replay']==target['replay'] and t==target['task'],'packaged input')
        actual=policy(actor_spec,seat,t['policy_seed'],cache)
        with gzip.open(verify(r['replay']),'rt',encoding='utf8') as f:data=json.load(f)
        n=0
        for pos,pair in enumerate(data['steps'][:-1]):
            entry=pair[seat]
            if entry['status']!='ACTIVE':continue
            action=data['steps'][pos+1][seat]['action']
            wanted=action['action'] if isinstance(action,dict) else action
            value=actual.choose(entry['observation']);validate_action(entry['observation'],value)
            check(value==wanted,'mismatched DM4 replay '+str(t['id']));n+=1
        check(n==target['verified_legal_calls'] and actual.invalid==0,'replay length')
        cache[actual.dm5_key]=(actual.model,actual.features);actual.close()
        rechecked.append(dict(id=t['id'],frames=n,replay=r['replay']))
    check(len(rechecked)==30 and sum(x['frames'] for x in rechecked)==existing['actions_checked'],'incumbent checks incomplete')
    h['baseline_parity']=locked('DM4_INCUMBENT_PARITY.json',dict(exact=True,uploaded_id=59733136,archive=sub['archive'],model=MODEL,deck=D1,
       actual_DM5_arm_replayed=rechecked,recorded_package_on_same_calls=ref(REL/'PACKAGE_PARITY.json'),verified_actions=existing['actions_checked'],entry_sha256=hashlib.sha256(files['main.py']).hexdigest(),test_replays_opened=0))
    print(h['baseline_parity'],len(rechecked),existing['actions_checked'])
def module(f):
    spec=importlib.util.spec_from_file_location('dm5_offline_package',f)
    instance=importlib.util.module_from_spec(spec);spec.loader.exec_module(instance)
    return instance
def pick(h,arm):
    selected=[]
    for panel,limit in zip('ABCD',(8,8,12,2)):
        entries=load(verify(h['indices'][panel]));by_cell={}
        for row in sorted(entries,key=lambda x:x['task']['id']):
            t=row['task']
            if t['arm']==arm:by_cell.setdefault((t['opponent'],t['seat']),row)
        selected.extend(by_cell[k] for k in sorted(by_cell)[:limit])
    check(len(selected)==30 and len(set(r['replay']['sha256'] for r in selected))==30,'replay cohort')
    return selected
def release(s,h):
    import torch
    from dm2_release_validate import PackagedActor,materialize_package,parity
    from ptcg_lab.evaluate import load_official,play_series
    torch.set_num_threads(1)
    selection=load(verify(h['selection']));arm=selection['chosen']
    check(h['status']=='selection_complete' and set('ABCDE')<=set(h['indices']),'no early packaging')
    NEW.mkdir(parents=True,exist_ok=True);template=M/'dm5_package_template.py'
    if not (NEW/'package.py').exists():shutil.copyfile(template,NEW/'package.py')
    check(digest(template)==digest(NEW/'package.py'),'release script drift')
    mod=module(NEW/'package.py')
    archive=mod.freeze();files,manifest=mod.verified_member_map(archive)
    old=module(REL/'package.py').verified_member_map(REL/'submission.tar.gz')[0]
    changed=sorted(name for name in files if old.get(name)!=files[name])
    check(set(old)==set(files) and set(changed)<={'agent-spec.json','bundle/model.pt','bundle/spec.json','bundle/PB2-scientific-provenance.json','package-manifest.json'} and not manifest['energy_rule_enabled'],'reviewed code identity')
    dest=M/'package_validation_BO3';dest.mkdir(exist_ok=False)
    errors=M/'PACKAGE_ISOLATED_STDERR.log'
    with tempfile.TemporaryDirectory(prefix='dm5-isolated-',dir=NEW) as temp:
        unpacked=Path(temp).resolve();check(unpacked.parent==NEW,'extraction root')
        materialize_package(unpacked,files)
        proofs=parity(unpacked,errors,pick(h,arm))
        parity_ref=put(NEW/'PACKAGE_PARITY.json',dict(exact=True,at=utcnow(),selected=arm,archive=ref(archive),
              unique_complete_replays=len(proofs),full_replays=proofs,actions_checked=sum(x['verified_legal_calls'] for x in proofs),
              package_model_sha256=manifest['model_sha256'],exact_D1=D1,network_and_subprocess_and_external_asset_reads_blocked_in_entry=True))
        series=[];factory=load_official(dest);others={};op=load(DM4/'spec.json')
        for i in range(10):
            uid=52000000+i;seat=i%2;seed=202612129000+2*i
            other=policy(op,1-seat,seed,others)
            packed=PackagedActor(unpacked,seat,seed+seat,errors);packed.name=arm;packed.identity['id']=arm
            try:
                cfg=dict(candidate={'id':arm},reference=op,cell_id='dm5_official_vs_incumbent',policy_seed=seed-2*uid,PF1_stream_replay=True,save_all_replays=True)
                doc=play_series(factory,cfg,uid,dest,candidate_factory=lambda *_:packed,reference_factory=lambda *_:other)
                check(doc['statuses']==['DONE','DONE'] and len(doc['games']) in (2,3) and doc['candidate_seat']==seat
                      and not any(doc[k] for k in ('error','policy_invalid_count','internal_random_fallback_count')),'entry BO3')
                others[other.dm5_key]=(other.model,other.features)
                series.append(dict(series=ref(dest/'results'/f'{uid}.json'),replay=ref(dest/f'episode-{uid}.json.gz'),seat=seat,outcome=doc['result'],
                     CPU_seconds=dict(packed.CPU_round_seconds),framework_max=max(doc['framework_round_seconds_max_observed'].values())))
            finally:
                if packed.process.poll() is None:packed.close()
    cpu=max(t for row in series for rd,t in row['CPU_seconds'].items() if int(rd)>0)
    framework=max(x['framework_max'] for x in series)
    check(0<archive.stat().st_size<197.7*2**20 and len(series)==10 and len(proofs)==30 and 0<max(cpu,framework)<300,'deployment gate')
    status='RECOMMENDED_FOR_INDEPENDENT_VALIDATION' if selection['passes_scientific_gates'] else 'NOT_PROMOTED'
    release=put(NEW/'RELEASE_VALIDATION.json',dict(at=utcnow(),passed=True,selected=arm,archive=ref(archive),package_code=ref(NEW/'package.py'),bytes=archive.stat().st_size,MiB=archive.stat().st_size/2**20,
        exact_parity=parity_ref,manifest=ref(NEW/'package-manifest.json'),model_sha256=manifest['model_sha256'],exact_deck_sha256=D1,changed_members_from_verified_DM4=changed,
        same_main_and_full_dependency_set=True,isolated_entry=True,complete_official_BO3=len(series),full_series=series,opponent=ARMS[0],
        maximum_package_CPU_seconds_per_round=cpu,maximum_framework_seconds_per_round=framework,official_round_budget_seconds=600,
        illegal_actions=0,crashes=0,timeouts=0,random_fallbacks=0,Kaggle_uploads=0,status=status))
    promotion=put(NEW/'PROMOTION_STATUS.json',dict(selected=arm,status=status,selection=h['selection'],release=release,incumbent_preserved=59733136,
          other_active_id=59696926,champion_changed=False,Kaggle_uploads=0,requires_final_independent_validation=True))
    h.update(release=release,promotion=promotion,status='release_validated')
    s['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in NEW.rglob('*') if f.is_file())/GIB
    print(status,arm,ref(archive),cpu,framework)
if __name__=='__main__':
    key=sys.argv[1];check(key in ('incumbent','release'),'offline only')
    controlled(key,'engineering',1800,.4 if key=='incumbent' else 1,incumbent if key=='incumbent' else release)
