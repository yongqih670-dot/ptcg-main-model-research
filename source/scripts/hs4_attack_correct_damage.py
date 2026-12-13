"""Recount each historical native damage event once before any fresh paired scoring."""
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
from random import Random
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs3_hand_reset import paired_native_engine
from ptcg_lab.hs4_attack import matched_native_root
from ptcg_lab.hs4_attack_damage import native_attack
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_replay_audit import exact_world,permuted_world
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_attack_history import ATTACK,strict_missed
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import ref,verify


def main():
    started=time.monotonic(); dir=ATTACK; cfg=read_json(dir/'HISTORY_PROTOCOL_RUNTIME_REPAIR.json')
    original=read_json(dir/'HISTORY_RESULTS.json'); used=read_json(dir/'PREREGISTRATION_STORAGE_AMENDMENT.json')
    if (used['history']!=ref(dir/'HISTORY_RESULTS.json') or used['history_protocol']!=ref(dir/'HISTORY_PROTOCOL_RUNTIME_REPAIR.json')
            or original['fresh_BO3_opened']):
        raise ValueError('Historical input differs from the fixed pre-scoring audit')
    roster=read_json(verify(cfg['source_roster'])); sources=read_json(verify(cfg['bound_history']))
    old={s['source_SHA256']:s for s in map(json.loads,verify(original['source_journal']).read_bytes().splitlines())}
    engine=paired_native_engine(verify(roster['windows_native']).resolve())
    path=dir/'VERIFIED_HISTORY_BO3.jsonl'; report=dir/'VERIFIED_HISTORY_RESULTS.json'
    if path.exists() or report.exists():
        raise FileExistsError(path)
    settings=cfg['native']; totals=Counter(); mech=Counter()
    with ExitStack() as stack:
        archives=[stack.enter_context(ZipFile(ROOT/a['path'])) for a in sources['archives']]
        for s in sources['subjects']:
            if time.monotonic()-started>180:
                raise TimeoutError('Small isolated historical recheck reached its ceiling')
            digest,replay=source_episode(archives,s); aligned,_=extract_aligned(replay,digest,native_archive=True)
            if digest!=s['source_SHA256'] or trajectory_sha(aligned)!=s['public_trajectory_SHA256']:
                raise ValueError('Corrected count input differs from the original historical anchor')
            frames=replay['steps'][0][0]['visualize']; lookup={a['step']:(a,t) for a,t in aligned}
            corrected=[]
            for clue in old[digest]['roots']:
                a,t=lookup[clue['step']]; obs=a['observation']; seat=a['seat']
                token=replay['steps'][a['step']][seat]['observation']['search_begin_input']
                full=exact_world(obs,frames[t['visual_index']]['current'])
                rng=Random(f'history-attack:{settings["world_seed"]}:{digest}:{a["step"]}')
                rebuilt=[]
                for i in range(settings['historical_worlds']):
                    world=permuted_world(full,rng) if i else full; seed=rng.getrandbits(32)
                    try:
                        root=engine.begin(token.encode('ascii'),world)
                        if matched_native_root(root,obs)!='matched':
                            raise ValueError('Previously matched native attack root changed')
                        pair={name:native_attack(engine,root,obs,action,seed,settings['action_limit']) for name,action in
                            (('A',clue['A_action']),('alternative',[clue['alternative']]))}
                        rebuilt.append({**pair,'strict_missed_KO':strict_missed(pair)})
                    finally:
                        engine.end()
                old_exact=clue['native'][0]; exact=rebuilt[0]; factual=clue['factual_resolution']
                parity=all(exact['A'][k]==factual[k] for k in ('logged_damage','lethal_discard','prizes'))
                totals.update(roots=1,strict_missed_native_KO=int(exact['strict_missed_KO']),factual_baseline_agreement=int(parity),
                    permuted_all_strict=int(all(r['strict_missed_KO'] for r in rebuilt)),
                    corrected_exact_alt_damage=int(old_exact['alternative']['logged_damage']!=exact['alternative']['logged_damage']),
                    original_end_turn=int(clue['original_attack'] is None))
                if exact['strict_missed_KO']:
                    mech[str(clue['alternative_attack'])]+=1
                corrected.append({'step':clue['step'],'public_SHA256':clue['public_SHA256'],'A_action':clue['A_action'],
                    'target_hp':clue['target_hp'],'target_card':clue['target_card'],'attack_id':clue['alternative_attack'],
                    'A_original_attack':clue['original_attack'],'factual_resolution':factual,'native':rebuilt})
            append_series(path,{'source_SHA256':digest,'candidate_seat':s['candidate_seat'],'opponent_id':s['opponent_id'],
                'roots':corrected})
            totals['BO3']+=1
        atomic_json(report,{'at':utcnow(),'original_history':used['history'],'source_journal':ref(path),**totals,
            'native_KO_by_legal_alternate_attack':dict(mech),
            'scope':'Use actual board HP transitions while the original active remains in play and first removal evidence once. Opponent view may replay the full attack after single-step logs. Original and intermediate prefix-only readouts remain archived. Same roots, native adapter, exact resources, seeded permutations, legal actions and policies. No generated source replay opened.',
            'prefix_only_result':ref(dir/'CORRECTED_HISTORY_RESULTS.json'),
            'runtime':ref(ROOT/'ptcg_lab/hs4_attack_damage.py'),'CPU_seconds':time.monotonic()-started})
        print(json.dumps(read_json(report)),flush=True)


if __name__=='__main__':
    main()
