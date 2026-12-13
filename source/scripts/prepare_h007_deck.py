"""Freeze the preregistered one-card pivot; does not train, evaluate or submit."""
import copy
import shutil
import sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.public_cg.api import all_card_data


def main():
    anchor=read_json(ROOT/'research/opponents/release_anchor.json');source=ROOT/anchor['spec']['path']
    for file in ('model.pt','main.py','deck.csv'):
        if sha256(source/file)!=anchor['files'][file]:raise ValueError('Frozen anchor changed')
    target=ROOT/'agents/candidates/h007-prime-catcher'
    if target.exists():raise ValueError('Never overwrite a registered deck candidate')
    deck=list(map(int,(source/'deck.csv').read_text().split()));before=Counter(deck)
    if len(deck)!=60 or before[1080]!=1 or before[1088]!=0:raise ValueError('Unexpected parent deck')
    cards={c.cardId:c for c in all_card_data()};deck[deck.index(1080)]=1088;after=Counter(deck)
    if not cards[1080].aceSpec or not cards[1088].aceSpec or cards[1080].cardType!=cards[1088].cardType:raise ValueError('ACE SPEC type mismatch')
    if sum(cards[i].aceSpec*n for i,n in after.items())!=1 or (after-before)!=Counter({1088:1}) or (before-after)!=Counter({1080:1}):raise ValueError('Not a single legal ACE SPEC replacement')
    target.mkdir(parents=True)
    for folder in ('ptcg','data'):shutil.copytree(source/folder,target/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for file in ('model.pt','main.py','LICENSE'):shutil.copy2(source/file,target/file)
    (target/'deck.csv').write_text(''.join(str(i)+'\n' for i in deck),encoding='utf-8')
    spec={**anchor['spec'],'id':'ppo-zero-prime-catcher','path':target.relative_to(ROOT).as_posix()}
    atomic_json(target/'provenance.json',{'created_at':utcnow(),'parent_manifest_sha256':sha256(ROOT/'research/opponents/release_anchor.json'),
        'model_sha256':sha256(target/'model.pt'),'main_sha256':sha256(target/'main.py'),'deck_sha256':sha256(target/'deck.csv'),
        'replacement':{'remove':{'card_id':1080,'count':1},'add':{'card_id':1088,'count':1}},
        'cards':{str(i):{'name':cards[i].name,'card_type':cards[i].cardType,'ace_spec':cards[i].aceSpec,'text':[s.text for s in cards[i].skills]} for i in (1080,1088)},
        'static_legality':'One ACE SPEC Item for another, absent in original; 60 cards; other counts and all policy/model/package files unchanged',
        'submitted':False})
    atomic_json(target/'spec.json',spec)
    cfg=read_json(ROOT/'configs/evaluation/h005_turn_order_screen.json')
    cfg.update(hypothesis_id='H007',low_cost_pivot=True,policy_seed=2026102322,
        primary_change='Only deck card 1080 Unfair Stamp x1 replaced by 1088 Prime Catcher x1; frozen zero-seat greedy PPO',
        success_criteria='Fixed 240 BO3; stratified complete-series comparison; no reliability failures; last pivot allowance; cannot promote or submit without independent evidence')
    for cell in cfg['matchups']:
        if cell['cell_id'].startswith('turn-order-'):
            cell['cell_id']=cell['cell_id'].replace('turn-order-','prime-catcher-',1);cell['candidate']=copy.deepcopy(spec)
    for contrast in cfg['contrasts']:contrast['candidate_cell']=contrast['candidate_cell'].replace('turn-order-','prime-catcher-',1)
    atomic_json(ROOT/'configs/evaluation/h007_prime_catcher_screen.json',cfg)
    smoke=copy.deepcopy(cfg);smoke.pop('contrasts');smoke['matchups']=[c for c in smoke['matchups'] if c['cell_id'].startswith('prime-catcher-')]
    for cell,n in zip(smoke['matchups'],(14,12,12,12)):cell['series_count']=n
    smoke.update(series_count=50,low_cost_pivot=False,policy_seed=2026102323,evaluation_stage='engineering_smoke',success_criteria='50 complete official BO3; valid new-card contexts; no errors/invalid/timeouts/random fallback; no promotion')
    atomic_json(ROOT/'configs/evaluation/h007_prime_catcher_smoke.json',smoke)
    print({'spec':str(target/'spec.json'),'new_deck_sha256':sha256(target/'deck.csv'),'model_unchanged':sha256(target/'model.pt')==anchor['files']['model.pt']})


if __name__=='__main__':main()
