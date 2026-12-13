"""Find original legal attacks that fail the same-turn proof on dev replays."""
import gzip
import json
import time

from pb2_d_lethal_prove import NativeAudit, Search, load_cases, origin_at
from pb2_d_lethal_scan import ROOT, STUDY, checked, atomic_json, reference, read_json


def run():
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    begin, cpu = time.monotonic(), time.process_time()
    plan, rows = load_cases('DEV')
    deck = [int(n) for n in (ROOT/plan['D']['path']/'deck.csv').read_text(encoding='utf-8-sig').split()]
    built = read_json(STUDY/'NATIVE_BUILD_V3.json')['library']
    original = json.loads(checked(plan['official_engine']))['files']['cg/cg.dll']
    for src in (built,original):
        if reference(ROOT/src['path']) != src:
            raise ValueError('Fixture engine differs from its binding')
    checked_plan = read_json(STUDY/'PROTOCOL.json')
    dev = NativeAudit(ROOT/built['path'])
    reference_engine = NativeAudit(ROOT/original['path'])
    examples = {}
    tested, coin_count, opponent_count = 0, 0, 0
    for scanned, row in rows:
        if 'windows' not in scanned or not scanned['windows']:
            continue
        seat = row['task']['seat']
        ep = json.loads(gzip.decompress(checked(row['source'])))
        for window in scanned['windows']:
            for root in window['roots']:
                if 'attack' not in root['offer']:
                    continue
                if time.monotonic()-begin > checked_plan['budget']['native_fixture_wall_seconds']:
                    raise TimeoutError('Native negative fixture reached its time limit')
                obs, token = origin_at(ep, seat, root['step'])
                for choice in root['offer']['attack']:
                    try:
                        a, b = (engine.root(token,obs,deck) for engine in (dev,reference_engine))
                        na, issue, end = dev.guarded_step(a,[choice])
                        nb = reference_engine.step(b,[choice])
                        ca, cb = (n['observation']['current'] for n in (na,nb))
                        sa = na['observation']['select']
                        tested += 1
                        record = {'series_id':row['series_id'],'task':row['task'],'source':row['source'],
                                  'trajectory':row['trajectory'],'round':window['round'],'turn':window['turn'],
                                  'step':root['step'],'action':[choice],'option':obs['select']['option'][choice],
                                  'D_factual_action':root['action'],'factual_game':window['factual'],
                                  'own_prizes':root['prizes']}
                        if end and not issue and ca['result'] != seat and cb['result'] != seat:
                            examples.setdefault('legal_attack_reaches_turn_end_without_win',{
                                **record,'native_after_turn':ca['turn'],'native_after_result':ca['result'],
                                'official_after_turn':cb['turn'],'official_after_result':cb['result']})
                        if sa and sa['context'] == 46 and not issue:
                            coin_count += 1
                            if 'coin' not in examples:
                                search = Search(dev, obs, time.monotonic()+2, 24, 384)
                                facts = []
                                for i in range(len(sa['option'])):
                                    value, _ = search.step(na,[i],1,0,0,True)
                                    facts.append({'option':sa['option'][i], 'guaranteed_win':value})
                                status, _ = search.solve(na,1,0,0,True)
                                if status is True and not all(f['guaranteed_win'] is True for f in facts):
                                    raise AssertionError('Coin was treated as actor choice')
                                examples['coin'] = {**record,'coin_outcomes':facts,'certified':status,
                                                    'unknown':dict(search.unknown)}
                        if sa and ca['yourIndex'] != seat:
                            opponent_count += 1
                            if 'opponent_choice' not in examples and not issue and not end:
                                search = Search(dev, obs, time.monotonic()+2,24,384)
                                result, _ = search.solve(na,1,0,0,True)
                                examples['opponent_choice'] = {**record,'opponent_menu':sa,'certified':result,
                                    'unknown':dict(search.unknown),'response_nodes':dict(search.response_nodes)}
                    finally:
                        dev.end()
                        reference_engine.end()
    if 'legal_attack_reaches_turn_end_without_win' not in examples:
        raise ValueError('No actual native negative fixture recovered')
    atomic_json(STUDY/'DEV_NEGATIVE_FIXTURES.json', {
        'actual_attack_roots':tested,'immediate_coin_roots':coin_count,'immediate_other_actor_roots':opponent_count,
        'examples':examples,'engine':built,'official':original,'runtime':reference(ROOT/'scripts/pb2_d_lethal_negative_fixture.py'),
        'wall_seconds':time.monotonic()-begin,'process_cpu_seconds':time.process_time()-cpu,
    })


if __name__ == '__main__':
    run()
