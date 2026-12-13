"""Bind the original HS2 archive and select matched complete-series WDL frames."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pb1_replays import trajectory_digest
from scripts.hs4_register import AUTONOMY, ref, verify

HS2 = AUTONOMY/'activations/HS2-scale-prediction-20261116'
STUDY = AUTONOMY/'activations/HS2-current-hand-outcome-20261206'
STAGE = 'HS2_CURRENT_HAND_OUTCOME'
TRAIN_COUNT = 3072
DEVELOPMENT_COUNT = 192


def order(*fields):
    return hashlib.sha256(':'.join(map(str, ('HS2WDL-v1', *fields))).encode()).hexdigest()


def raw_source(row, archive=None):
    path = ROOT/row['path']
    if row.get('archive_member'):
        if archive is not None:
            data = archive.read(row['archive_member'])
        else:
            with zipfile.ZipFile(path) as own:
                data = own.read(row['archive_member'])
    else:
        with gzip.open(path, 'rb') as stream:
            data = stream.read()
    digest = hashlib.sha256(data).hexdigest()
    if row.get('raw_sha256') and digest!=row['raw_sha256']:
        raise ValueError(f'Original archived replay SHA differs for {row["episode_id"]}')
    return json.loads(data), digest


def public_digest(samples, episode):
    def entries():
        for actor, _ in samples:
            action = episode['steps'][actor['step']+1][actor['seat']]['action']
            yield {**actor, 'action': action['action'] if isinstance(action,dict) else action}
    return trajectory_digest(entries())


def original_sources():
    selection = read_json(HS2/'MODEL_SELECTION_BEFORE_TEST.json')
    if selection['selected_variant']!='large':
        raise ValueError('Wrong original model selection')
    verify(selection['models']['large'])
    original = read_json(verify(selection['model_protocol']))
    for f in original['training_source_hashes']:
        if f['path']!='ptcg_lab/hand_belief.py':
            verify(f)
    index_file = verify(original['data_index'])
    index = read_json(index_file)
    roster_file = verify(index['roster'])
    roster = read_json(roster_file)
    source_by_id = {s['episode_id']:s for s in roster['sources']}
    pools = defaultdict(list)
    for row in index['sources']:
        old = source_by_id[row['episode_id']]
        if not (ROOT/old['path']).is_file():
            raise FileNotFoundError(old['path'])
        if row['status']!='aligned':
            continue
        pools[row['partition']].append({**{k:old.get(k) for k in ('episode_id','date','path','archive_member')},
                                       'raw_sha256':row['source_raw_sha256'],
                                       'public_trajectory_sha256':row['public_trajectory_sha256']})
    fingerprints = [r['public_trajectory_sha256'] for r in index['sources']]
    if len(set(fingerprints))!=len(fingerprints) or len(pools['train'])!=12525 or len(pools['validation'])!=800:
        raise ValueError('Historical HS2 whole-source counts or deduplication differ')
    used_ids = {r['episode_id'] for r in index['sources']} | set(map(str,roster['protected_IDs']))
    excluded = set(fingerprints)|set(roster['protected_public_trajectory_sha256'])
    quarantine = []
    for item in roster['source_refs'][:2]:
        path = verify(item)
        prior = read_json(path)
        quarantine.append(item)
        for rows in (prior.get('sources', ()),prior.get('episodes', ())):
            for row in rows:
                used_ids.add(str(row['episode_id']))
                if row.get('visible_BO3_trajectory_sha256'):
                    excluded.add(row['visible_BO3_trajectory_sha256'])
    for name in ('FROZEN_MANIFEST.json','BULK_SOURCE_INDEX.json','QUALITY_AUDIT.json'):
        path = AUTONOMY/'proposals/high-score-replays-20261116'/name
        prior = read_json(path)
        quarantine.append(ref(path))
        for rows in (prior.get('episodes', ()),prior.get('rows', ()), prior.get('sources', ())):
            if isinstance(rows,dict):
                used_ids.update(map(str, rows))
            else:
                used_ids.update(str(row['episode_id']) for row in rows if 'episode_id' in row)
    mismatch = [{**f, 'present_sha256':sha256(ROOT/f['path']), 'used_in_WDL_training':False}
                for f in original['training_source_hashes'] if f['path']=='ptcg_lab/hand_belief.py']
    return selection, index_file, roster_file, index, pools, used_ids, excluded, quarantine, mismatch


def sealed_pool(excluded_ids):
    base = AUTONOMY/'proposals/high-score-replays-20261116'
    archives = [*base.glob('official-packages/*.zip'),
                *(AUTONOMY/'proposals/high-score-replays-plus10000-20261116/official-packages').glob('*.zip')]
    pool = {}
    catalog_refs = []
    for path in sorted(archives):
        day = path.stem
        manifest = base/'catalog'/f'{day}-manifest.csv'
        catalog_refs.append(ref(manifest))
        with zipfile.ZipFile(path) as archive, manifest.open(encoding='utf-8-sig',newline='') as rows:
            official = {e['episode_id']:e for e in csv.DictReader(rows)}
            for member in archive.infolist():
                eid = Path(member.filename).stem
                if eid in excluded_ids or eid not in official or not member.filename.endswith('.json'):
                    continue
                entry = official[eid]
                if eid in pool:
                    raise ValueError('Replay ID appears in multiple remainder archives')
                pool[eid] = {'episode_id':eid,'date':day,'path':path.relative_to(ROOT).as_posix(),
                             'archive_member':member.filename,'zip_member_crc32':member.CRC,
                             'raw_bytes':member.file_size,'min_score':float(entry['min_score'])}
    return list(pool.values()), catalog_refs


def register_inventory():
    STUDY.mkdir(exist_ok=True)
    destination = STUDY/'SOURCE_INVENTORY.json'
    if destination.exists():
        print(ref(destination), flush=True)
        return
    selection, index_file, roster_file, index, pools, used_ids, excluded, quarantine, mismatch = original_sources()
    test_pool, catalogs = sealed_pool(used_ids)
    picks = {}
    for key,n in (('train',TRAIN_COUNT),('validation',DEVELOPMENT_COUNT)):
        picks[key] = sorted(pools[key],key=lambda r:order(key,r['episode_id']))[:n]
    draw = next(r for r in index['sources'] if r['partition']=='train'
                and any(g['winner']==2 for g in r['summary']['complete_games']))
    draw_source = next(s for s in pools['train'] if s['episode_id']==draw['episode_id'])
    raw, _ = raw_source(draw_source)
    aligned, summary = extract_aligned(raw, draw_source['episode_id'])
    label_counters = Counter((actor['seat'], target['game_outcome'],
                              summary['complete_games'][actor['round']-1]['winner']) for actor,target in aligned)
    if any(label != (1 if winner==2 else 2*int(winner==seat)) for seat,label,winner in label_counters):
        raise ValueError('Physical seats and current-actor WDL labels differ')
    if not all(any(s==seat and label==1 and win==2 for s,label,win in label_counters) for seat in (0,1)):
        raise ValueError('Draw fixture does not exercise both physical seats')
    identity = public_digest(aligned,raw)
    if identity!=draw_source['public_trajectory_sha256']:
        raise ValueError('Original historical public fingerprint is not reproduced')
    atomic_json(destination,{'at':utcnow(),'historical_selected_large':selection['models']['large'],
       'old_model_selection':ref(HS2/'MODEL_SELECTION_BEFORE_TEST.json'),'old_data_index':ref(index_file),
       'old_data_roster':ref(roster_file),'additional_quarantine':quarantine,'official_manifest_refs':catalogs,
       'historical_hand_sampling_dependency':mismatch,
       'replay_schema':'HS1 exact current frame, physical seat, public legal choice, own hand and subsequent recorded action alignment',
       'historical_aligned':{k:len(v) for k,v in pools.items()},'historical_blind_quarantined':800,
       'all_historical_roster_original_files_exist':True,'protected_fingerprint_count':len(excluded),
       'protected_ids':sorted(used_ids),'protected_public_trajectories':sorted(excluded),
       'same_rows_to_both_arms':picks,'pre_alignment_untouched_zip_member_pool':test_pool,
       'remainder_zip_members_by_day':Counter(r['date'] for r in test_pool),
       'unopened_meaning':'Remainder exclude original HS1 and HS2 identifiers and the separate materialized top-rank audit. Some raw package members may have undergone public legality/transport scans. No private labels or outcomes from this remainder were opened by this experiment. Prove exact fingerprint disjointness at opening, retain failed slots and never select on results.',
       'recorded_real_draw_fixture':{'source':draw_source,'games':summary['complete_games'],
          'checked_frames_by_physical_seat_label_winner':[[*k,v] for k,v in sorted(label_counters.items())]},
       'sorting_sources':'Will be newly generated normal full BO3 via the frozen DH1-off official panel, with independent task roster. Old DH archive is development-only.'})
    print(ref(destination), {'historical_train':len(pools['train']),'matched_train':TRAIN_COUNT,
          'development':DEVELOPMENT_COUNT,'remainder_zip_members':len(test_pool),
          'remainder_days':dict(Counter(r['date'] for r in test_pool)),'real_draw':draw['episode_id']},flush=True)


def episode_labels(episode, row, expected_fingerprint=None):
    aligned, summary = extract_aligned(episode,row['episode_id'])
    fingerprint = public_digest(aligned,episode)
    if expected_fingerprint and fingerprint!=expected_fingerprint:
        raise ValueError('The verified original training public-trajectory fingerprint differs')
    return aligned, summary, fingerprint


def select_frames(aligned, episode_id):
    groups = defaultdict(list)
    for actor, target in aligned:
        obs = actor['observation']
        turn = obs['current']['turn']
        if turn<=0:
            continue
        category = 0 if turn<=4 else 1 if turn<=10 else 2
        groups[actor['round'],actor['seat'],category].append((actor,target))
    rounds = sorted({k[0] for k in groups})
    if not rounds:
        raise ValueError('No eligible frames for a complete source')
    frames = []
    for game in rounds:
        seats = sorted({s for g,s,c in groups if g==game})
        for seat in seats:
            stages = sorted({c for g,s,c in groups if g==game and s==seat})
            for category in stages:
                pool = groups[game,seat,category]
                chosen = sorted(pool,key=lambda pair:order(episode_id,'frame',category,pair[0]['step']))[:2]
                for actor,target in chosen:
                    frames.append((actor,target,category,1/(len(rounds)*len(seats)*len(stages)*len(chosen)),
                                   len(chosen)/len(pool)))
    if abs(sum(f[3] for f in frames)-1)>1e-8:
        raise ValueError('Complete-source frame weights do not sum to one')
    return frames


if __name__=='__main__':
    register_inventory()
