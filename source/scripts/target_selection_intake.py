"""Generate fresh complete BO3 and count outcome-independent selection opportunities."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.token_features import forced_selection
from scripts.decision_opportunity_probe import rank
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import live_source
from scripts.target_selection_audit import CONTEXTS


def effect_key(cur, menu):
    effect = menu.get('effect') or {}
    return (cur['round'],cur['turn'],menu['context'],effect.get('id'),effect.get('serial'),effect.get('playerIndex'))


def source_counts(episode, task):
    """Use only the pre-action states and exogenous task seed to sample roots."""
    seat = task['seat']
    choices = {ctx:[] for ctx in CONTEXTS}
    representative = []
    raw = Counter()
    possible = Counter()
    previous = None
    root_in_effect = False
    for step,states in enumerate(episode['steps'][:-1]):
        node = states[seat]
        if node['status']!='ACTIVE' or not node['observation'].get('select'):
            if any(x['status']=='ACTIVE' for x in states):
                previous = None
            continue
        obs = node['observation']
        cur, menu = obs['current'], obs['select']
        if cur['turn']<=0:
            continue
        ctx = menu['context']
        forced = forced_selection(menu)
        if not forced and menu.get('deck') is None and (((cur['turn']+1)^cur['firstPlayer'])&1)==seat:
            representative.append((step,ctx))
        if ctx not in CONTEXTS:
            previous = None
            continue
        key = effect_key(cur,menu)
        same = key==previous
        previous = key
        if not same:
            possible[ctx]+=1
            root_in_effect = False
        if forced:
            continue
        raw[ctx]+=1
        if root_in_effect:
            continue
        root_in_effect = True
        choices[ctx].append({'step':step,'round':cur['round'],'turn':cur['turn'],
            'token_present':bool(obs.get('search_begin_input')),'deck_selection':menu.get('deck') is not None,
            'menu':len(menu['option']),'min_count':menu['minCount'],'max_count':menu['maxCount'],
            'damage_remaining':menu['remainDamageCounter']})
    seed = str(task['policy_seed'])
    strata = {}
    for ctx,opts in choices.items():
        picked = min(opts,key=lambda x:rank(seed,f'DH6-intake-{ctx}',x['step'])) if opts else None
        strata[ctx] = {'raw_nonforced_prompts':raw[ctx],'all_effect_events_including_forced':possible[ctx],
                       'eligible_initial_effects':len(opts),'sample':picked,'sample_inclusion':1/len(opts) if opts else None,
                       'initial_menu_coverage':[sum(o['token_present'] for o in opts),
                                                sum(not o['deck_selection'] for o in opts)]}
    uniform = min(representative,key=lambda x:rank(seed,'DH6-intake-uniform',x[0])) if representative else None
    return {'by_context':strata,'representative_eligible_count':len(representative),'representative':uniform}


def worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.evaluate import load_official

    torch.set_num_threads(1)
    p = read_json(parameters)
    config = read_json(verify(p['protocol']))
    for item in config['runtime']:
        verify(item)
    settings = read_json(verify(config['calibration_protocol']))
    for component in read_json(verify(settings['native_windows_official']))['files'].values():
        verify(component)
    binding = read_json(verify(settings['official_formal_binding']))
    runtime = DirectHandRuntime(ROOT,binding)
    out = parameters.parent
    make = load_official(out)
    journal = out/'INTAKE.jsonl'
    exclusions = set(config['schedule_exclusions'])
    for task in p['tasks']:
        if time.time()>p['deadline_unix']-30:
            raise TimeoutError('The frozen intake pilot exceeded its time bound')
        started = time.monotonic()
        result = live_source(out,task,binding,runtime,make)
        trace = result['source_trace_sha256']
        if trace in exclusions:
            raise ValueError('An intake series repeats an earlier complete source')
        exclusions.add(trace)
        with gzip.open(verify(result['source']),'rt',encoding='utf-8') as stream:
            e = json.load(stream)
        counts = source_counts(e,task)
        append_series(journal,{**result,**counts,'elapsed_source_seconds':time.monotonic()-started})
        atomic_json(out/'PROGRESS.json',{'last_task':task['id'],'at':utcnow()})
    atomic_json(out/'RESULT.json',{'journal':ref(journal),'tasks':[x['id'] for x in p['tasks']]})


if __name__=='__main__':
    worker(Path(sys.argv[1]).resolve())
