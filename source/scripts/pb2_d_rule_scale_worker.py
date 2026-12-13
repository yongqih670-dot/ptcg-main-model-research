"""Run one officially accepted PB2-D overlay BO3 per durable attempt receipt."""
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.direct_hand_agent import DirectHandOpponent
from ptcg_lab.evaluate import load_official, play_series
from ptcg_lab.fo_v2.durable import atomic_json as durable_json
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_data import public_digest
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import source_context
from scripts.pb2_d_rule_overlay import RuleOverlay, resources
from scripts.pb2_d_rule_worker import load_gzip


def runtime(plan):
    for item in plan['runtime']:
        verify(item)
    return resources(plan)


def attempt_id(case):
    t=case['task']; return 4*t['id']+2*(case['attempt']-1)+t['seat']


def start_path(lane, case):
    return lane/'started'/f'{attempt_id(case)}.json'


def record_path(lane, case):
    return lane/'attempt-records'/f'{attempt_id(case)}.json'


def classify(lane,case,plan,interrupted=False):
    t=case['task']; ident=attempt_id(case)
    result=lane/'results'/f'{ident:05d}.json'; replay=lane/f'episode-{ident:05d}.json.gz'
    row={'task':t,'attempt':case['attempt'],'series_id':ident,'start':ref(start_path(lane,case))}
    if not result.exists():
        if not interrupted:
            raise ValueError('The official per-episode completion receipt is missing')
        return {**row,'status':'technical_interruption','retained_replay':ref(replay) if replay.exists() else None}
    if not replay.is_file():
        raise ValueError('Official series completion exists without its committed replay')
    row.update(series=ref(result),source=ref(replay))
    series=read_json(result)
    if series['candidate_seat']!=t['seat'] or series['cell_id']!=t['opponent'] or series['series_id']!=ident:
        raise ValueError('Official episode receipt differs from its frozen slot')
    if series['policy_invalid_count'] or 'TIMEOUT' in series['statuses'] or series['internal_random_fallback_count']:
        return {**row,'status':'policy_protocol_failure','statuses':series['statuses']}
    if series['statuses']!=['DONE','DONE'] or series['result'] not in ('win','loss','draw'):
        return {**row,'status':'technical_failure','statuses':series['statuses']}
    actual=series['identities'][t['seat']]
    if actual['model_sha256']!=plan['D']['model_sha256'] or actual['rule_arm']!=t['arm']:
        raise ValueError('A normal BO3 does not identify the bound original D and rule arm')
    diag,=series['policy_diagnostics'][t['seat']]
    episode=load_gzip(replay); aligned,*_=source_context(episode,row['source']['sha256'])
    return {**row,'status':'accepted','episode_id':episode['id'],'trajectory':public_digest(aligned,episode),
            'actor_sha':diag['actor_observation_trace_sha256']}


def evaluate(lane,case,plan,panel,make,shared,cache):
    t=case['task']; n=attempt_id(case); seat=t['seat']
    actor=RuleOverlay(plan['D'],seat,t['policy_seed'],t['arm'],shared)
    if cache:
        actor.model,actor.features=cache
    settings={'candidate':plan['D'],'reference':panel['opponents'][t['opponent']],'cell_id':t['opponent'],
              'policy_seed':t['policy_seed']-2*n,'PF1_stream_replay':True,'save_all_replays':True}
    durable_json(start_path(lane,case),{'at':utcnow(),'case':case,'series_id':n})
    play_series(make,settings,n,lane,candidate_factory=lambda *_:actor,reference_factory=DirectHandOpponent)
    if not cache and actor.model is not None:
        cache.extend((actor.model,actor.features))
    row=classify(lane,case,plan)
    durable_json(record_path(lane,case),row)
    return row


def run(path):
    cfg=read_json(path); plan=read_json(verify(cfg['protocol']))
    panel=read_json(verify(plan['official_panel']))
    torch.set_num_threads(1)
    shared=runtime(plan); cache=[]; lane=path.parent; make=load_official(lane)
    journal=lane/'JOURNAL.jsonl'
    for i,case in enumerate(cfg['assignments'],1):
        if time.time()>=cfg['deadline']-600:
            raise TimeoutError('The owned wall ticket cannot admit another complete BO3')
        row=evaluate(lane,case,plan,panel,make,shared,cache)
        append_series(journal,row)
        atomic_json(lane/'PROGRESS.json',{'at':utcnow(),'completed':i,'scheduled':len(cfg['assignments'])})
    atomic_json(lane/'RESULT.json',{'at':utcnow(),'journal':ref(journal),'attempted':len(cfg['assignments'])})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
