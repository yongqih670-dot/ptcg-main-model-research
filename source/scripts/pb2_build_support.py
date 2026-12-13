"""Append public card/attack support; preserve every trained legacy row."""
from pathlib import Path
import argparse,collections,copy,json,re,shutil,sys,time
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def tokens(value):return set(re.findall(r'[a-z0-9]+',value.lower()))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();run=ROOT/'runs'/a.run
    torch.set_num_threads(2);torch.manual_seed(2026111101)
    source=ROOT/'agents/learned/pb1-native-candidate-da197928-v2'
    target=ROOT/'agents/learned/pb2-shared-support-v1'
    if target.exists():raise FileExistsError('Preserve an existing migrated model')
    target.mkdir();meta=read_json(ROOT/'ptcg_lab/public_cg/metadata.json');cards=meta['cards'];attacks=meta['attacks']
    for child in ['ptcg','data']:shutil.copytree(source/child,target/child,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copyfile(source/'deck.csv',target/'deck.csv')
    card_count=max(c['cardId'] for c in cards)+2;attack_count=max(c['attackId'] for c in attacks)+2
    skills={};legacy_skill_count=0
    for c in cards:
        for sk in c['skills'][:2]:skills.setdefault((sk['name'],sk['text']),len(skills)+1)
        if c['cardId']==1267:legacy_skill_count=len(skills)
    skill_count=max(448,len(skills)+17)
    buffers=target/'ptcg/rl/buffers.py';text=buffers.read_text(encoding='utf-8')
    for old,new in [('N_CARDS = 1267 + 17',f'N_CARDS = {card_count}'),('N_ATTACKS = 1556 + 17',f'N_ATTACKS = {attack_count}')]:
        if text.count(old)!=1:raise ValueError('Reviewed legacy vocabulary site differs')
        text=text.replace(old,new)
    buffers.write_text(text,encoding='utf-8')
    tables=target/'ptcg/rl/cards.py';text=tables.read_text(encoding='utf-8')
    text=text.replace('N_SKILLS = 421 + 27',f'N_SKILLS = {skill_count}')
    for block in ['        if a.attackId > 1556:   # playground attacks: not in the trained vocab\n            continue\n','        if i > 1267:   # playground cards: read the UNK row (see model.py)\n            continue\n']:
        if text.count(block)!=1:raise ValueError('Reviewed legacy table boundary differs')
        text=text.replace(block,'')
    tables.write_text(text,encoding='utf-8')
    model_file=target/'ptcg/rl/model.py';text=model_file.read_text(encoding='utf-8')
    start=text.index('        # Playground compat: ids past the first-edition pool')
    end=text.index('\n',text.index('        att = torch.cat([att[:1557]',start))
    text=text[:start]+'        # PB2: every public engine ID has its own supported table row.\n'+text[end+1:]
    model_file.write_text(text,encoding='utf-8')
    oldtext=np.load(source/'data/embed_pca.npz');provenance={}
    def nearest(item,candidates,kind):
        words=tokens(str(item.get('name',''))+' '+str(item.get('text','')))
        scored=[]
        for candidate in candidates:
            other=tokens(str(candidate.get('name',''))+' '+str(candidate.get('text','')))
            score=len(words&other)/max(1,len(words|other))
            if kind=='cards':
                score+=.6*(item['cardType']==candidate['cardType'])+.3*(item['energyType']==candidate['energyType'])
                score+=.2*(item['evolutionType']==candidate['evolutionType'])+.1*(item['ex']==candidate['ex'])
                score+=.1*(item.get('evolvesFrom') is not None and item.get('evolvesFrom')==candidate.get('evolvesFrom'))
            scored.append((score,candidate))
        return [x[1] for x in sorted(scored,key=lambda x:-x[0])[:3]]
    newtext={}
    for kind,count,old_limit,items,idkey in [('cards',card_count,1267,cards,'cardId'),('attacks',attack_count,1556,attacks,'attackId')]:
        old=oldtext[kind];arr=np.zeros((count,old.shape[1]),np.float32);arr[:old_limit+1]=old[:old_limit+1]
        candidates=[x for x in items if x[idkey]<=old_limit]
        mapping={}
        for item in items:
            idx=item[idkey]
            if idx>old_limit:
                chosen=nearest(item,candidates,kind);ids=[x[idkey] for x in chosen]
                arr[idx]=old[ids].mean(0);mapping[str(idx)]=ids
        if kind=='cards':arr[-1]=old[-1]
        newtext[kind]=arr;provenance[kind]=mapping
    skill_items=[{'id':i,'name':k[0],'text':k[1]} for k,i in skills.items()]
    old=oldtext['skills'];arr=np.zeros((skill_count,old.shape[1]),np.float32);arr[:legacy_skill_count+1]=old[:legacy_skill_count+1];mapping={}
    candidates=[x for x in skill_items if x['id']<=legacy_skill_count]
    for item in skill_items:
        if item['id']>legacy_skill_count:
            ids=[x['id'] for x in nearest(item,candidates,'skills')];arr[item['id']]=old[ids].mean(0);mapping[str(item['id'])]=ids
    newtext['skills']=arr;provenance['skills']=mapping
    np.savez(target/'data/embed_pca.npz',**newtext)
    from ptcg_lab.tr17_rl_core import RLFeatures
    features=RLFeatures(target)
    from ptcg.rl.model import PTCGTransformer,arch_from_state_dict
    from ptcg.rl.cards import build_tables,load_text_tables
    from ptcg_lab.tr17_policy_extensions import ZoneMemoryPolicy
    original=torch.load(source/'model.pt',map_location='cpu',weights_only=True)
    base_state={k.removeprefix('base.'):v for k,v in original.items() if k.startswith('base.')}
    options={'zone_readout':True,'memory_size':128,'heads':4}
    model=ZoneMemoryPolicy(PTCGTransformer(**arch_from_state_dict(base_state,heads=8),critic='blind'),features.b,options)
    state=model.state_dict();fresh_buffers={'base.'+k for k in ['card_static','card_attacks','card_skills','att_static','card_text','att_text','skill_text']}
    changed=[]
    for key,value in original.items():
        if key in fresh_buffers:continue
        if state[key].shape==value.shape:state[key]=value.clone()
        elif state[key].ndim==value.ndim and state[key].shape[1:]==value.shape[1:] and state[key].shape[0]>=value.shape[0]:
            state[key][:value.shape[0]]=value;changed.append(key)
        else:raise ValueError('Unexpected model architecture migration: '+key)
    for key,kind in [('base.card_id_emb.weight','cards'),('base.attack_id_emb.weight','attacks'),('base.skill_id_emb.weight','skills')]:
        for index,parents in provenance[kind].items():state[key][int(index)]=original[key][parents].mean(0)
    model.load_state_dict(state,strict=True)
    for key,value in original.items():
        limit=(1268 if key=='base.card_id_emb.weight' else 1557 if key=='base.attack_id_emb.weight' else legacy_skill_count+1 if key=='base.skill_id_emb.weight' else None)
        if key in fresh_buffers:continue
        if limit is not None:
            if not torch.equal(model.state_dict()[key][:limit],value[:limit]):raise ValueError('Trained legacy parameter rows changed')
        elif key not in changed and not torch.equal(model.state_dict()[key],value):raise ValueError('Inherited model tensor changed')
    ct,ca,cs,at=build_tables()
    if any(not np.any(ct[c['cardId']]) for c in cards):raise ValueError('Public card lacks static semantics')
    if any(ca[c['cardId'],j]!=aid for c in cards for j,aid in enumerate(c['attacks'][:4])):raise ValueError('Attack identity lost')
    model.zero_grad(set_to_none=True);cv,av=model.base._card_table()
    # Actual new-card and new-attack pathways, not just a vocabulary-size test.
    (cv[1406].square().sum()+av[1748].square().sum()).backward()
    if not model.base.card_id_emb.weight.grad[1406].abs().sum()>0 or not model.base.attack_id_emb.weight.grad[1748].abs().sum()>0:
        raise ValueError('New public identifiers cannot receive training gradients')
    model.zero_grad(set_to_none=True);torch.save(model.state_dict(),target/'model.pt')
    restored=torch.load(target/'model.pt',map_location='cpu',weights_only=True)
    if any(not torch.equal(restored[k],v) for k,v in model.state_dict().items()):raise ValueError('Migrated checkpoint did not restore exactly')
    spec=read_json(source/'spec.json');spec.update(id=target.name,path=target.relative_to(ROOT).as_posix(),model_sha256=sha256(target/'model.pt'),feature_schema='zone-gru-v2-public1431-v1',PB2_shared_public_support=True,PB1_compatibility_probe_only=False)
    atomic_json(target/'spec.json',spec)
    report={'at':utcnow(),'complete':True,'source_model_sha256':sha256(source/'model.pt'),'target_bundle':target.relative_to(ROOT).as_posix(),'target_model_sha256':sha256(target/'model.pt'),
        'public_cards':len(cards),'public_attacks':len(attacks),'N_CARDS':card_count,'N_ATTACKS':attack_count,'N_SKILLS':skill_count,
        'legacy_card_IDs_0_through1267_and_attack_IDs_0_through1556_preserved':True,'all_other_inherited_parameter_tensors_exact':True,
        'all_public_card_static_and_attack_links_present':True,'new_MegaExcadrill_card_and_attack_gradients_nonzero':True,
        'cold_model_serialization_exact':True,'new_text_initialization':'mean of three metadata/name/text-nearest legacy channels; approximate transfer, not newly pretrained text embeddings',
        'initialization_mapping':provenance,'model_migration_not_scientific_optimizer_updates':True,'scientific_PPO_credit':0,'reserved_test_opened':False,
        'files':{p.relative_to(target).as_posix():sha256(p) for p in target.rglob('*') if p.is_file()}}
    atomic_json(run/'metrics.json',report);atomic_json(ROOT/'research/autonomy/activations/PB2-coverage-20261111/SHARED_PUBLIC_SUPPORT.json',report)
    print({k:v for k,v in report.items() if k in ['complete','public_cards','public_attacks','N_SKILLS','target_model_sha256']})

if __name__=='__main__':main()
