"""Freeze expanded whole-BO3 inputs before new labels, models, or outcomes."""
from pathlib import Path
from collections import Counter
import hashlib,json,zipfile
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    BASE.mkdir(exist_ok=False)
    old=ROOT/'research/autonomy/activations/HS1-hand-search-20261115'
    first=ROOT/'research/autonomy/proposals/high-score-replays-20261116'
    second=ROOT/'research/autonomy/proposals/high-score-replays-plus10000-20261116'
    protected=set(read_json(first/'PROTECTED_PARTITIONS.json')['episode_ids'])
    roster=read_json(old/'DATA_ROSTER_FROZEN.json')
    protected_hashes={v['visible_BO3_trajectory_sha256'] for v in roster['sources'] if v['episode_id'] in protected}
    for name in ['research/autonomy/activations/PB1-public-replay-20261109/SUPERVISION_SPLIT_FROZEN.json',
                 'research/autonomy/activations/PB2-coverage-20261111/opponent-data/FROZEN_COHORT.json']:
        for row in read_json(ROOT/name)['groups']:
            if row['partition']!='train':
                protected.add(row['episode_id'])
                if row.get('visible_BO3_trajectory_sha256'):protected_hashes.add(row['visible_BO3_trajectory_sha256'])
    packages={}
    for path in [first/'BULK_DOWNLOAD_ACCOUNTING.json',second/'DOWNLOAD_ACCOUNTING.json']:
        for day,row in read_json(path)['completed'].items():
            packages[day]={**row,'dataset_version':row.get('dataset_version',1)}
    candidates={};excluded=[]
    for row in read_json(old/'TRAIN_VALIDATION_INPUTS_FROZEN.json')['episodes']:
        if row['partition']!='train':continue
        value={**row,'storage_kind':'gzip','raw_sha256':row['source_raw_sha256'],
               'stored_sha256':row['compressed_sha256'],'stored_bytes':row['compressed_bytes'],
               'public_trajectory_sha256':row['visible_BO3_trajectory_sha256'],'previous_training':True}
        candidates[row['episode_id']]=value
    newcomers=read_json(first/'FUTURE_TRAINING_CANDIDATES.json')['sources']+read_json(second/'ALL_NORMAL_UNIQUE_REPLAYS.json')['sources']
    members={day:set(zipfile.ZipFile(ROOT/package['path']).namelist()) for day,package in packages.items()}
    for row in newcomers:
        eid=row['episode_id']
        if eid in protected:
            excluded.append({'episode_id':eid,'reason':'existing_validation_or_test_ID'});continue
        package=packages[row['date']];member=row.get('archive_member',eid+'.json')
        assert member in members[row['date']]
        value={**row,'storage_kind':'official_zip_member','path':package['path'],
               'archive_member':member,'archive_sha256':package['sha256'],
               'raw_sha256':row['raw_sha256'],'previous_training':False}
        if eid in candidates:
            excluded.append({'episode_id':eid,'reason':'duplicate_official_ID'});continue
        candidates[eid]=value
    assert not (set(candidates)&protected)
    old_train=[v for v in candidates.values() if v['previous_training']]
    fresh=sorted((v for v in candidates.values() if not v['previous_training']),
                 key=lambda v:hashlib.sha256(('HS2-split-20261116|'+v.get('step_payload_sha256',v['raw_sha256'])).encode()).hexdigest())
    for i,row in enumerate(fresh):row['partition']='test' if i<800 else 'validation' if i<1600 else 'train'
    for row in old_train:row['partition']='train'
    sources=sorted([*old_train,*fresh],key=lambda v:(v['partition'],v['episode_id']))
    counts=Counter(v['partition'] for v in sources);assert counts['train']>=12000
    for row in old_train:
        path=ROOT/row['path'];assert path.is_file() and path.stat().st_size==row['stored_bytes']
    for package in packages.values():
        path=ROOT/package['path'];assert path.is_file() and path.stat().st_size==package['bytes']
    source_refs=[ref(old/'DATA_ROSTER_FROZEN.json'),ref(old/'TRAIN_VALIDATION_INPUTS_FROZEN.json'),
                 ref(first/'FUTURE_TRAINING_CANDIDATES.json'),ref(second/'ALL_NORMAL_UNIQUE_REPLAYS.json')]
    frozen={'at':utcnow(),'schema':'HS2_whole_BO3_roster_v1','seed':2026111601,'sources':sources,
        'counts_before_incremental_chronological_alignment':dict(counts),'source_refs':source_refs,
        'protected_IDs':sorted(protected),'protected_public_trajectory_sha256':sorted(protected_hashes),
        'excluded':excluded,'existing_old_training_always_train':True,
        'post_alignment_common_public_trajectory_dedup_required_before_training':True,
        'cross_partition_duplicate_priority':'test then validation then train; remove all conflicting train/validation copies',
        'no_outcome_or_winner_selection':True,'fresh_holdout_meaning':'Not used for new optimization/selection; prior raw/public quality audit exposure and teacher-name overlap disclosed',
        'no_deck_family_training_filter':True,'both_seats_are_views_not_additional_BO3':True}
    atomic_json(BASE/'DATA_ROSTER_FROZEN.json',frozen)
    atomic_json(BASE/'OFFICIAL_PACKAGES_FROZEN.json',{'at':utcnow(),'packages':list(packages.values())})
    delivery=read_json(second/'DELIVERY_REPORT.json')
    report={'at':utcnow(),'formal_unique_downloaded_official_sources':delivery['total_formal_downloaded_unique_sources'],
        'retained_downloaded_packages':len(packages),'package_bytes':sum(v['bytes'] for v in packages.values()),
        'normal_incremental_sources_prechecked':len(newcomers),'old_training_sources_reused':len(old_train),
        'allocated_complete_source_BO3_before_label_alignment':dict(counts),'protected_old_IDs':len(protected),
        'metadata_excluded':len(excluded),'actual_successfully_optimized_BO3':0,
        'roster':ref(BASE/'DATA_ROSTER_FROZEN.json'),'packages':ref(BASE/'OFFICIAL_PACKAGES_FROZEN.json'),
        'original_download_roundtrip_and_CRC_evidence_reused':True,'no_scientific_updates_yet':True}
    atomic_json(BASE/'ACTUAL_DATA_INVENTORY.json',report);print(json.dumps(report))


if __name__=='__main__':main()
