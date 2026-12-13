"""Check the single public reply condition's scope and native mechanism on old sources."""
import gzip
import json
from collections import Counter
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import components
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import LOCK, state_for_study
from scripts.phantom_followup_control import rows
from scripts.phantom_reaction_audit import PARENT, STUDY
from scripts.phantom_reaction_readout import metadata
from scripts.phantom_reaction_worker import prepare, scan, score


def run_census(state):
    started = time.monotonic()
    prior = state['forward_phases'][PARENT]
    diagnosis = ref(STUDY/'REACTION_DIAGNOSIS.json')
    audited = read_json(verify(diagnosis))
    added = audited['summaries']['added']
    if (added['pairs']!=256 or added['source_flags']['original_front_KO_only_after_redirect']<4
            or added['source_flags']['original_front_KO_with_same_counter']<=
            added['source_flags']['promoted_different_counter_after_KO']):
        raise ValueError('The visible front exposure mechanism lacks reproducible development support')
    model_cards, model_attacks = metadata()
    totals = Counter()
    cells = Counter()
    old_candidates = []
    for row in rows(prior,'survey'):
        if time.monotonic()-started>=900:
            raise TimeoutError('The prospective old source scope scan exceeded its limit')
        task = row['task']
        with gzip.open(verify(row['source']),'rt',encoding='utf-8') as handle:
            result = scan(json.load(handle),task['seat'],model_cards,model_attacks)
        totals.update(sources=1, attack= result['family_count'], eligible=result['in_scope'],
                      change_sources=bool(result['opportunities']), change_roots=len(result['opportunities']))
        if result['opportunities']:
            cells[task['opponent'],task['seat']]+=1
            old_candidates.append({**{k:row[k] for k in ('task','source','source_trace_sha256')},
                                   'roots':result['opportunities']})
    if totals['sources']!=1024:
        raise ValueError('Old source sample is not the complete sealed source cohort')
    out = STUDY/'DEVELOPMENT_CENSUS.json'
    atomic_json(out,{'at':utcnow(),'prior':prior['decision'],'diagnosis':diagnosis,'counts':totals,
                     'cells':[list(key)+[n] for key,n in sorted(cells.items())],'candidates':old_candidates,
                     'runtime':[ref(Path(__file__)),ref(ROOT/'scripts/phantom_reaction_worker.py'),
                                ref(ROOT/'ptcg_lab/phantom_reaction_rule.py'),ref(ROOT/'ptcg_lab/public_cg/metadata.json')],
                     'seconds':time.monotonic()-started,'development_only':True})
    print(ref(out),totals,flush=True)


def fixture(state):
    started = time.monotonic()
    prior = read_json(verify(state['forward_phases'][PARENT]['protocol']))
    binding = read_json(verify(prior['panel']))
    runtime,engine,sampler = components(read_json(verify(prior['calibration'])))
    population = read_json(STUDY/'DEVELOPMENT_CENSUS.json')['candidates']
    attempts = []

    def check():
        if time.monotonic()-started>=600:
            raise TimeoutError('The old native fixture exceeded its fixed time limit')

    for row in population[:8]:
        case = {**{key:row[key] for key in ('task','source','source_trace_sha256')}, **row['roots'][0]}
        prepared, issue = prepare(case,runtime,sampler,engine,check)
        if issue:
            attempts.append({'case':case,'issue':issue})
            continue
        outputs = []
        score(case,prepared,engine,binding,check,outputs.append,1)
        worlds = [world for bank in outputs for world in bank['pairs']]
        if all(row['mechanical'] for row in worlds):
            out = STUDY/'NATIVE_ATTACK_FIXTURE.json'
            atomic_json(out,{'at':utcnow(),'case':case,'worlds':worlds,'earlier_checks':attempts,
                             'seconds':time.monotonic()-started,'development_only':True})
            print(ref(out),case['task']['id'],flush=True)
            return
        attempts.append({'case':case,'worlds':worlds})
    raise ValueError(f'No exact legal active choice fixture among the first {len(attempts)} old candidates')


if __name__=='__main__':
    with exclusive(LOCK):
        current = state_for_study()
        if not (STUDY/'DEVELOPMENT_CENSUS.json').exists():
            run_census(current)
        if not (STUDY/'NATIVE_ATTACK_FIXTURE.json').exists():
            fixture(current)
