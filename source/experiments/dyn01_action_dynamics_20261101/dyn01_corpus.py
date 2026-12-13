"""DYN01 corpus builder: clean single-action transitions from official episodes.

Rule (frozen with the protocol): official CABT v2 episodes parsed by the
project-validated extract_episode; per seat, consecutive decision pairs with
SAME turn AND every logs-delta event's playerIndex == acting seat (clean
single-step transitions), single-option action (len==1); deduplicated by
(pre_fingerprint, action, succ_fingerprint); split by episode group_id hash
(80/10/10, complete-BO3 groups, no same-game leakage). Cap 20,000 transitions.
"""
import gzip,json,hashlib,random,sys
from pathlib import Path
import numpy as np
NV02P=Path(__file__).resolve().parent
PROJECT=NV02P.parents[1]
NV01=PROJECT/'experiments'/'nv01_m1_overnight_20261031'
sys.path.insert(0,str(NV01/'source'))
from ptcg_lab.replay_data import extract_episode,actor_observation

CAP=20000
SEED=20261102

def fingerprint(visible):
    return hashlib.sha256(json.dumps(visible,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def iter_episode_files(sample=None):
    files=sorted(Path('D:/project/runs').glob('*/episode-*.json.gz'))
    if sample is not None:
        rng=random.Random(SEED);files=sorted(rng.sample(files,sample))
    return files

def build(sample_episodes=1500,progress=None):
    """Returns transitions (list of dicts), stats."""
    transitions=[];st={'episodes':0,'failed':0,'pairs':0,'clean':0,'after_dedup':0,'excl_draw':0,'excl_handgain':0}
    seen_triples=set()
    for f in iter_episode_files(sample_episodes):
        if len(transitions)>=CAP:break
        try:
            ep=json.load(gzip.open(f,'rt',encoding='utf-8'))
            records,meta=extract_episode(ep,f.parent.name+'/'+f.stem)
        except Exception:
            st['failed']+=1;continue
        st['episodes']+=1
        by_seat={}
        for ri,r in enumerate(records):by_seat.setdefault(r['seat'],[]).append((ri,r))
        for seat,recs in by_seat.items():
            for (ia,a),(ib,b) in zip(recs,recs[1:]):
                st['pairs']+=1
                oa,ob=a['observation'],b['observation']
                if oa['current']['turn']!=ob['current']['turn']:continue
                la=oa.get('logs',[]);lb=ob.get('logs',[])
                delta=lb[len(la):] if lb[:len(la)]==la else None
                if delta is None:continue
                if any(e.get('playerIndex') not in (None,seat) for e in delta):continue
                # no-draw filter: the successor must not contain random/hidden
                # outcomes. Acting seat's deckCount unchanged and handCount not
                # increased => no draw or deck-search effect in the transition.
                pa=oa['current']['players'][seat];pb=ob['current']['players'][seat]
                if pb.get('deckCount')!=pa.get('deckCount'):st['excl_draw']+=1;continue
                if pb.get('handCount',0)>pa.get('handCount',0):st['excl_handgain']+=1;continue
                if len(a['action'])!=1:continue
                key=(a['observation_sha256'],tuple(a['action']),fingerprint(b['observation']))
                if key in seen_triples:continue
                seen_triples.add(key)
                transitions.append({'group_id':a['group_id'],'split':a['split'],'seat':seat,
                    'episode_file':str(f),'rec_index_a':ia,'rec_index_b':ib,
                    'pre_obs':actor_observation(a['observation']),'action':list(a['action']),
                    'succ_obs':actor_observation(b['observation']),
                    'pre_fp':a['observation_sha256'],'succ_fp':fingerprint(b['observation']),
                    'own_deck':a['own_deck'],'round':a['round']})
                st['after_dedup']+=1
                if len(transitions)>=CAP:break
            if len(transitions)>=CAP:break
        if progress and st['episodes']%200==0:progress(st)
    st['after_dedup']=len(transitions)
    return transitions,st

if __name__=='__main__':
    t,st=build()
    out=NV02P/'candidate'/'corpus.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({'stats':st,'transitions':t},ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'stats':st,'file':str(out),'bytes':out.stat().st_size}))
