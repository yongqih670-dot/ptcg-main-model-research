"""Build one shared WDL feature cache from exact replay alignment."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
import torch

from ptcg_lab.hs2_features import stacked
from ptcg_lab.hs2_predictor import load
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_data import episode_labels, raw_source, select_frames
from scripts.hs4_register import ref, verify


def opponent_name(episode, seat):
    names=episode.get('info',{}).get('TeamNames')
    if isinstance(names,list) and len(names)==2:
        return str(names[1-seat])
    return 'unavailable'


@torch.inference_mode()
def features(predictor, frames, episode):
    observations=[a['observation'] for a,_,_,_,_ in frames]
    for obs in observations:
        cur=obs['current']
        if cur['players'][1-cur['yourIndex']].get('hand') not in (None,[]):
            raise ValueError('Public WDL encoder would receive opponent private cards')
    states=predictor.model.encode_state(*stacked([predictor.encoder.state(o) for o in observations]))
    hands,_,_=predictor.encoder.hands([sorted(t['opponent_hand']) for _,t,_,_,_ in frames])
    public_counts=[o['current']['players'][1-o['current']['yourIndex']]['handCount'] for o in observations]
    if any(len(row[1]['opponent_hand'])!=n for row,n in zip(frames,public_counts,strict=True)):
        raise ValueError('Frame and truth public hand counts disagree')
    records=[{'id':a['id'],'game':a['round'],'seat':a['seat'],'stage':phase,'turn':o['current']['turn'],
              'relative_wdl':t['game_outcome'],'visible_sha256':t['public_sha256'],'visual_index':t['visual_index'],
              'weight':weight,'inclusion':prob,'public_hand_count':n,
              'unknown_vocabulary':int((h==1).sum()),'opponent':opponent_name(episode,a['seat'])}
             for (a,t,phase,weight,prob),o,n,h in zip(frames,observations,public_counts,hands,strict=True)]
    return states.numpy(), hands.numpy().astype(np.uint16), records


def run(parameters):
    cfg=read_json(parameters)
    scope=read_json(verify(cfg['protocol']))
    inv=read_json(verify(scope['inventory']))
    torch.set_num_threads(1)
    predictor=load(verify(inv['historical_selected_large']))
    out=parameters.parent
    memo=out/'SOURCE_ROWS.jsonl'
    vectors, hands, rows=[],[],[]
    offset=0
    started=time.monotonic()
    excluded=set(inv['protected_public_trajectories']) if cfg['mode']=='blind' else set()
    with ExitStack() as close:
        archives={}
        for i,job in enumerate(cfg['assignments'],1):
            if time.time()>=cfg['deadline']-45:
                raise TimeoutError('The WDL alignment tranche approached its wall deadline')
            part, source=job['part'],job['source']
            base={'partition':part,'episode_id':source['episode_id'],'date':source['date'],'scheduled_order':job['order']}
            path=source['path']
            if source.get('archive_member') and path not in archives:
                archives[path]=close.enter_context(zipfile.ZipFile(ROOT/path))
            try:
                archive=archives.get(path)
                if part=='blind':
                    member=archive.getinfo(source['archive_member'])
                    if (member.CRC,member.file_size)!=(source['zip_member_crc32'],source['raw_bytes']):
                        raise ValueError('Registered unopened archive member identity changed')
                episode,digest=raw_source(source,archive)
                aligned,summary,trajectory=episode_labels(episode,source,source.get('public_trajectory_sha256'))
                if trajectory in excluded:
                    raise ValueError('protected_or_repeated_complete_public_trajectory')
                selected=select_frames(aligned,source['episode_id'])
                x,h,f=features(predictor,selected,episode)
                vectors.append(x);hands.append(h)
                excluded.add(trajectory)
                rows.append({**base,'status':'scored_input','fingerprint':trajectory,'raw_sha256':digest,
                             'frame_offset':offset,'frame_count':len(f),'frames':f,
                             'games':summary['complete_games'],'aligned_actions':summary['aligned_decisions']})
                offset+=len(f)
            except (ValueError,KeyError,TypeError,IndexError) as issue:
                if cfg['mode']!='blind':
                    raise
                rows.append({**base,'status':'unavailable','reason':str(issue)[:240]})
            append_series(memo,{k:v for k,v in rows[-1].items() if k!='frames'})
            if i%16==0 or i==len(cfg['assignments']):
                atomic_json(out/'PROGRESS.json',{'completed':i,'scheduled':len(cfg['assignments']),
                                                 'verified_frames':offset,'mode':cfg['mode']})
    if offset:
        np.savez(out/'FEATURES.npz',state=np.concatenate(vectors),hands=np.concatenate(hands))
        encoded=ref(out/'FEATURES.npz')
    else:
        encoded=None
    dest=out/'ROWS.json.gz'
    with gzip.open(dest,'xt',encoding='utf-8',compresslevel=4) as stream:
        json.dump(rows,stream,ensure_ascii=False,separators=(',',':'))
    atomic_json(out/'RESULT.json',{'at':utcnow(),'source_rows':ref(dest),'cache':encoded,
                    'counts':dict(Counter(r['status'] for r in rows)),'selected_frames':offset,
                    'attempted':len(rows),'seconds':time.monotonic()-started})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
