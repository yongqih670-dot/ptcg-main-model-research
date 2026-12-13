"""Rejoin all archived early WDL frames to the original actor-visible menus."""
import json
from pathlib import Path
import sys
import time
import zipfile
from contextlib import ExitStack
from collections import Counter, defaultdict

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs1_replay_labels import canonical_sha
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.replay_data import actor_observation
from scripts.hs2_hand_outcome_data import raw_source
from scripts.hs4_register import ref,verify


GROUPS=('all_early','main','to_hand','to_hand_searching_deck','to_bench_or_field',
        'main_observed_end','main_observed_attach','main_observed_evolve')


def classify(menu,action):
    groups=['all_early']
    ctx=menu['context']
    if ctx==0:
        groups.append('main')
        if len(action)==1:
            label={14:'main_observed_end',8:'main_observed_attach',9:'main_observed_evolve'}.get(menu['option'][action[0]]['type'])
            if label:
                groups.append(label)
    if ctx==7:
        groups.append('to_hand')
        if menu.get('deck') is not None:
            groups.append('to_hand_searching_deck')
    if ctx in (5,6):
        groups.append('to_bench_or_field')
    return groups


def lane(path):
    config=read_json(path)
    protocol=read_json(verify(config['protocol']))
    verify(protocol['prior_forecast'])
    dest=path.parent/'JOURNAL.jsonl'
    with ExitStack() as contexts:
        archives={}
        for i,item in enumerate(config['assignments'],1):
            if time.time()>=config['deadline']-25:
                raise TimeoutError('Retrospective menu alignment reached its deadline')
            source=item['source']
            path_key=source['path']
            if path_key not in archives:
                archives[path_key]=contexts.enter_context(zipfile.ZipFile(ROOT/path_key))
            archive=archives[path_key]
            member=archive.getinfo(source['archive_member'])
            if (member.CRC,member.file_size)!=(source['zip_member_crc32'],source['raw_bytes']):
                raise ValueError('Source bytes differ from the original blind source record')
            episode,digest=raw_source(source,archive)
            if episode['statuses']!=['DONE','DONE'] or str(episode['info']['EpisodeId'])!=source['episode_id']:
                raise ValueError('Not the declared complete official development source')
            values=defaultdict(lambda:[0,0.,0.])
            for frame in item['frames']:
                episode_id,step,seat=frame['id'].rsplit(':',2)
                step,seat=int(step),int(seat)
                if episode_id!=source['episode_id'] or seat!=frame['seat']:
                    raise ValueError('Frame identifier disagrees with the registered episode or seat')
                row=episode['steps'][step][seat]
                view=actor_observation(row['observation'])
                if (row['status']!='ACTIVE' or view['current']['yourIndex']!=seat
                        or view['current']['turn']!=frame['turn'] or canonical_sha(view)!=frame['visible_sha256']):
                    raise ValueError('Public SHA, seat or chronological decision mismatch')
                action=episode['steps'][step+1][seat]['action']
                if isinstance(action,dict):
                    action=action['action']
                y=frame['relative_wdl']
                off,truth=frame['off_WDL'],frame['truth_WDL']
                gain=sum((b-float(y==k))**2-(a-float(y==k))**2 for k,(b,a) in enumerate(zip(off,truth,strict=True)))
                w=frame['weight']
                for group in classify(view['select'],action):
                    value=values[group]
                    value[0]+=1
                    value[1]+=w
                    value[2]+=gain*w
            append_series(dest,{'episode_id':source['episode_id'],'date':source['date'],'raw_sha256':digest,
                                'all_frames_visible_sha_verified':len(item['frames']),'groups':dict(values)})
            if i%10==0 or i==len(config['assignments']):
                atomic_json(path.parent/'PROGRESS.json',{'completed':i,'scheduled':len(config['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':len(config['assignments']),'journal':ref(dest)})


def report(records):
    import numpy as np
    from scripts.hs2_late_forecast import bootstrap

    matrix=np.asarray([[r['groups'].get(key,[0,0.,0.]) for key in GROUPS] for r in records])
    boot=bootstrap(matrix,[r['date'] for r in records],202612062601)
    totals=matrix.sum(axis=0)
    results={}
    for k,name in enumerate(GROUPS):
        n,w,numerator=totals[k]
        cases=boot[:,k]
        cases=cases[cases[:,1]>0]
        results[name]={'frames':int(n),'source_BO3':int((matrix[:,k,0]>0).sum()),
                       'Brier_gain':float(numerator/w),'95_exploratory':[float(x) for x in np.quantile(cases[:,2]/cases[:,1],[.025,.975])],
                       'fraction_all_early_weight':float(w/totals[0,1]),
                       'fraction_all_early_Brier_gain':float(numerator/totals[0,2])}
    return results


if __name__=='__main__':
    lane(Path(sys.argv[1]).resolve())
