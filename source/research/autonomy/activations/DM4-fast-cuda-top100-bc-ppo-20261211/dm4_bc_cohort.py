"""Freeze every supported legal Dragapult winner in the original BO3 split."""
from collections import Counter, defaultdict
import sys

from dm4_activate import AUTONOMY, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import publish
from dm3_common import CORPUS, DM1, deck_hash


def freeze():
    state=idle()
    phase=state['forward_phases']['DM4']
    if phase['status']!='engineering_accepted':
        raise RuntimeError('Freeze the scientific cohort only after measured DM4 engineering acceptance')
    protocol=load(verify(phase['protocol']))
    source=CORPUS/'RANKED_TRAINING_CANDIDATES.json'
    split_file=verify(protocol['original_split'])
    split=load(split_file)['split']
    if [len(split[k]) for k in ('train','validation','unopened_test')]!=[8075,1009,1009]:
        raise ValueError('Original whole-BO3 split changed')
    meta_path=DM1/'META_INPUT_ROWS.json'
    support_path=DM1/'TOP100_META_AND_DECKS.json'
    meta=load(meta_path)
    if verify(meta['manifest'])!=source:
        raise ValueError('The ranked corpus differs from the original native metadata audit')
    sources={x['episode_id']:x for x in load(source)['sources']}
    views={x['episode_id']:x for x in meta['rows']}
    own=meta['decks']
    all_ids=[item for ids in split.values() for item in ids]
    if len(all_ids)!=10093 or len(set(all_ids))!=10093 or set(all_ids)!=set(sources) or set(sources)!=set(views):
        raise ValueError('Original full-set identities differ')
    heldout=set(protocol['heldout_exact_sha256'])
    supported=load(support_path)['all_exact_deck_support']
    metadata_path=ROOT/'ptcg_lab/public_cg/metadata.json'
    metadata=load(metadata_path)
    cards={card['cardId']:card for card in metadata['cards']}
    if len(cards)!=1431 or len({row['attackId'] for row in metadata['attacks']})!=1755:
        raise ValueError('Frozen public model support differs')
    sys.path.insert(0,str(DM1))
    from dm1_meta import label
    eligible={key for key,deck in own.items() if supported[key]['full'] and label(deck,cards)[0]=='多龙巴鲁托 ex'}
    if any(len(own[key])!=60 or deck_hash(own[key])!=key for key in eligible):
        raise ValueError('Exact Dragapult 60-card catalog changed')
    reasons=defaultdict(Counter)
    groups=[]
    counts=Counter()
    by_deck=defaultdict(Counter)
    for partition in ('train','validation'):
        for episode in split[partition]:
            row,archive=views[episode],sources[episode]
            if (row['raw_sha256']!=archive['raw_sha256'] or not archive['normal_complete_BO3']
                    or not archive['all_source_actor_actions_checked_legal']):
                raise ValueError('Original official archive and legally audited metadata differ')
            if row['rewards'].count(1)!=1:
                reasons[partition]['no_unique_BO3_winner']+=1
                continue
            seat=row['rewards'].index(1)
            digest=row['decks'][seat]
            if digest in heldout:
                reasons[partition]['heldout_winner_exact_deck']+=1
                continue
            if digest not in eligible:
                reasons[partition]['other_archetype_or_unsupported']+=1
                continue
            groups.append({'episode_id':episode,'partition':partition,'winner_seat':seat,'winner_deck':digest,
                           'raw_sha256':archive['raw_sha256']})
            counts[partition]+=1
            by_deck[partition][digest]+=1
    if not all(counts[p] for p in ('train','validation')):
        raise ValueError('Both winner-only frozen cohorts need complete BO3s')
    cohort=STAGE/'FROZEN_BC_COHORT.json'
    save(cohort,{'at':utcnow(),'split':ref(split_file),'ranked_source':ref(source),'audited_source':ref(meta_path),
                 'public_support':ref(support_path),'public_card_metadata':ref(metadata_path),
                 'groups':groups,'counts':dict(counts),'counts_by_exact_deck':dict(by_deck),'filter_counts':dict(reasons),
                 'six_heldout_decks':sorted(heldout),'heldout_own_exact_deck_overlap':[],
                 'test_replays_opened':0,'PPO_effective_unique_credit':0})
    phase['cohort']=ref(cohort)
    phase['status']='BC_cohort_frozen'
    publish(state,'Compile all legal supported Dragapult winners using the frozen original ZIP manifest.')
    print(dict(counts),flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        freeze()
