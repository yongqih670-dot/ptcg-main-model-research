"""Freeze and compile one balanced, full-BO3 shared-opponent cohort."""
from pathlib import Path
from collections import defaultdict,Counter
import argparse,gzip,hashlib,json,os,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb1_bc_data import verified_series_games,compile_game,write_lossless_game
from ptcg_lab.pb1_replays import extract_public_episode,trajectory_digest
from ptcg_lab.pb1_data_contract import deck_digest
from ptcg_lab.pb1_supervision import class_key_encoder
from ptcg_lab.token_features import TokenFeatures

TASK=ROOT/'research/autonomy/proposals/PB2-coverage-expansion-20261111'
FOLDER=ROOT/'research/autonomy/activations/PB2-coverage-20261111/opponent-data'
def order(row):return hashlib.sha256(('PB2-opponent-cohort-20261111/'+row['episode_id']).encode()).hexdigest()
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}

def freeze():
    FOLDER.mkdir(exist_ok=True);path=FOLDER/'FROZEN_COHORT.json'
    if path.exists():return read_json(path)
    coverage=read_json(TASK/'COVERAGE_WITH_SUPPLEMENT.json');index=read_json(TASK/'DECK_SOURCE_INDEX.json')['decks']
    decks=[d for d in coverage['decks'] if d['priority_common_or_recent']]
    validation=set()
    for d in decks:
        rows=sorted({r['episode_id']:r for r in index[d['deck_sha256']]}.values(),key=order)
        preferred=[r for r in rows if int(order(r)[:8],16)%10==0]
        validation.update(r['episode_id'] for r in (preferred or rows)[:4])
    selected=defaultdict(dict);perdeck={}
    for d in decks:
        key=d['deck_sha256'];rows=sorted({r['episode_id']:r for r in index[key]}.values(),key=order)
        val=[r for r in rows if r['episode_id'] in validation][:4]
        recent=[r for r in rows if r['episode_id'] not in validation and r['period']=='recent']
        old=[r for r in rows if r['episode_id'] not in validation and r['period']=='old']
        train=(recent[:20]+old)[:40]
        seen={r['episode_id'] for r in train}
        train+=(r for r in recent[20:] if r['episode_id'] not in seen)
        train=train[:40]
        if not train or not val:raise ValueError('Each priority deck needs actual train and heldBO3 data')
        for partition,rows2 in [('train',train),('validation',val)]:
            for r in rows2:
                source=selected[r['episode_id']]
                if source and source['partition']!=partition:raise ValueError('A BO3 crossed train/validation roles')
                source.update(episode_id=r['episode_id'],group_id=r['group_id'],partition=partition,period=r['period'],date=r['date'])
                source.setdefault('seats',{})[str(r['seat'])]={'deck_sha256':key,'teacher_display_name':r['teacher_display_name'],'source_nonforced':r['nonforced_decisions']}
                for k in ['actor_audit_path','actor_audit_sha256','raw_source_path','raw_sha256']:
                    if k in r:source[k]=r[k]
        perdeck[key]={'archetype':d['archetype'],'train_BO3':len(train),'validation_BO3':len(val),'old_appearances':d['old_sample_appearances'],'recent_appearances':d['recent_supplement_appearances']}
    # IDs, not any held-out actions, enforce the original unopened test boundary.
    state=read_json(ROOT/'research/autonomy/state.json');reservation=state['forward_phases']['PB1']['offline_test_reservation']
    reserved=read_json(ROOT/reservation['path'])
    def ids(value):
        if isinstance(value,dict):
            result=set()
            if 'episode_id' in value:result.add(str(value['episode_id']))
            for k,v in value.items():
                if k in ('episode_ids','test_episode_ids','reserved_episode_ids'):result.update(map(str,v))
                elif isinstance(v,(dict,list)):result.update(ids(v))
            return result
        if isinstance(value,list):return set().union(*(ids(v) for v in value)) if value else set()
        return set()
    if set(selected)&ids(reserved):raise ValueError('Reserved test identifier entered development cohort')
    manifest={'at':utcnow(),'schema':'PB2_shared_opponent_cohort_v1','coverage':ref(TASK/'COVERAGE_WITH_SUPPLEMENT.json'),'source_index':ref(TASK/'DECK_SOURCE_INDEX.json'),
        'feature_support':ref(ROOT/'research/autonomy/activations/PB2-coverage-20261111/SHARED_PUBLIC_SUPPORT.json'),
        'supervision_allowed_deck_sha256':sorted(perdeck),'per_deck':perdeck,'groups':sorted(selected.values(),key=lambda x:x['episode_id']),
        'source_selection':'At most40 training BO3/deck: up to20 recent, then old, then remaining recent; SHA256 order, no result filtering. Up to4 validation BO3/deck, global BO3 holdout.',
        'split_unit':'whole BO3, both seats share partition','date_isolation':False,'teacher_alias_isolation':False,
        'purpose':'Opponent construction only; validation is teacher fit, not independent strength evidence. Date/teacher overlap explicitly allowed and reported.',
        'epochs':1,'actor_learning_rate':1e-5,'value_head_learning_rate':1e-4,'max_grad_norm':.5,'target_nonforced_per_batch':256,
        'seed':2026111101,'test_reserved_IDs_opened':False,'scientific_PPO_credit':0}
    atomic_json(path,manifest);return manifest

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();run=ROOT/'runs'/a.run
    manifest=freeze();features=TokenFeatures(ROOT/'agents/learned/pb2-shared-support-v1');instrumented=class_key_encoder(features.encode)
    recent={r['episode_id']:r for r in read_json(TASK/'SUPPLEMENT_AUDIT.json')['rows']}
    deadline=float(os.environ['PTCG_PB2_DEADLINE']);(FOLDER/'groups').mkdir(exist_ok=True);(FOLDER/'arrays').mkdir(exist_ok=True)
    totals=Counter();train=[];validation=[];sources={};perdeck=defaultdict(Counter)
    for i,group in enumerate(manifest['groups']):
        if time.time()>deadline-45:raise TimeoutError('Bounded compiler stopped with completed immutable groups retained; resume same cohort')
        gp=FOLDER/'groups'/(group['episode_id']+'.json')
        if gp.exists():
            compiled=read_json(gp)
            if compiled['source_group']!=group:raise ValueError('Completed compile group source changed')
        else:
            if group['period']=='old':games=verified_series_games(ROOT/group['actor_audit_path'],group['actor_audit_sha256'])
            else:
                path=ROOT/group['raw_source_path']
                if sha256(path)!=recent[group['episode_id']]['source']['stored_sha256']:raise ValueError('Retained recent source changed')
                with gzip.open(path,'rt',encoding='utf-8') as f:records,summary=extract_public_episode(json.load(f),group['group_id'])
                if trajectory_digest(records)!=recent[group['episode_id']]['visible_BO3_trajectory_sha256']:raise ValueError('Audited source trajectory changed')
                games=defaultdict(list)
                for row in records:games[(row['seat'],row['round'])].append(row)
            rows=[]
            for (seat,rd),records in sorted(games.items()):
                if str(seat) not in group['seats']:continue
                teacher=group['seats'][str(seat)]
                if deck_digest(records[0]['own_deck'])!=teacher['deck_sha256']:raise ValueError('Source exact teacher deck differs')
                arrays,metadata=compile_game(records,features,instrumented)
                if arrays is None:raise ValueError('Unexpected entirely forced actor game; preserve and inspect')
                metadata.update(partition=group['partition'],teacher_identity=teacher['teacher_display_name'],source_period=group['period'],source_date=group['date'])
                path=FOLDER/'arrays'/f"{group['episode_id']}-s{seat}-g{rd}.npz"
                receipt=write_lossless_game(path,arrays,metadata);receipt['path']=path.relative_to(ROOT).as_posix()
                rows.append({'arrays':receipt,'metadata':metadata})
            expected={seat for seat in group['seats']}
            if {str(r['metadata']['seat']) for r in rows}!=expected:raise ValueError('An eligible full actor seat is missing')
            compiled={'source_group':group,'episode_id':group['episode_id'],'games':rows};atomic_json(gp,compiled)
        outgames=[]
        for row in compiled['games']:
            array=row['arrays'];local=ROOT/array['path'];digest=array['sha256']
            remote='inputs/pb2-supervision/'+digest+'.npz'
            sources[digest]={'local_path':array['path'],'remote_path':remote,'sha256':digest,'bytes':array['bytes']}
            outgames.append({'arrays':{**array,'path':remote},'metadata':row['metadata']})
            totals['nonforced']+=row['metadata']['nonforced'];totals['actor_games']+=1;totals['compressed_bytes']+=array['bytes']
            key=deck_digest(row['metadata']['own_deck']);perdeck[key][group['partition']+'_nonforced']+=row['metadata']['nonforced']
        (train if group['partition']=='train' else validation).append({'episode_id':group['episode_id'],'games':outgames})
        atomic_json(run/'progress.json',{'at':utcnow(),'complete_BO3':i+1,'target_BO3':len(manifest['groups']),'totals':dict(totals)})
    dataset={'schema':'pb2_frozen_training_dataset_v1','frozen_supervision_manifest':ref(FOLDER/'FROZEN_COHORT.json'),
        'contract':{'whole_BO3_isolation':True,'actor_only':True,'full_game_BPTT':True,'date_isolation':False,'teacher_alias_isolation':False},
        'train_groups':train,'validation_groups':validation,'test_rows_included':False,'PPO_effective_unique_credit':0,
        'train_complete_BO3':len(train),'validation_complete_BO3':len(validation),
        'train_nonforced_decisions':sum(x['metadata']['nonforced'] for g in train for x in g['games']),
        'maximum_complete_actor_game_nonforced':max(x['metadata']['nonforced'] for g in train for x in g['games'])}
    atomic_json(FOLDER/'DATASET.json',dataset);atomic_json(FOLDER/'SOURCES.json',list(sources.values()))
    report={'at':utcnow(),'complete':True,'dataset':ref(FOLDER/'DATASET.json'),'source_map':ref(FOLDER/'SOURCES.json'),'frozen_cohort':ref(FOLDER/'FROZEN_COHORT.json'),
        'train_complete_BO3':len(train),'validation_complete_BO3':len(validation),'train_nonforced_decisions':dataset['train_nonforced_decisions'],
        'totals':dict(totals),'per_exact_deck':{k:dict(v) for k,v in perdeck.items()},'test_opened':False,'optimizer_steps':0}
    atomic_json(run/'metrics.json',report);atomic_json(FOLDER/'COMPLETE.json',report)
    print({k:v for k,v in report.items() if k not in ['per_exact_deck','totals']})

if __name__=='__main__':main()
