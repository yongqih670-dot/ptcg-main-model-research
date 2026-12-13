"""Bounded multiprocess benchmark of the official random policy and sample deck."""
import concurrent.futures as cf
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'data/competition/sample_submission/sample_submission/sample_submission'


def worker(index, barrier, seconds):
    import psutil
    sys.path.insert(0, str(SAMPLE))
    os.chdir(SAMPLE)
    from cg.game import battle_start, battle_select, battle_finish
    from main import agent, read_deck_csv
    random.seed(1000 + index)
    deck = read_deck_csv()
    # Warm up one game before synchronizing the timed interval.
    def game():
        obs, status = battle_start(deck, deck)
        if obs is None:
            raise RuntimeError(f'Invalid deck: {status.errorType}')
        steps = 0
        try:
            while obs['current']['result'] == -1 and steps < 20000:
                obs = battle_select(agent(obs))
                steps += 1
            if obs['current']['result'] == -1:
                raise RuntimeError('Game exceeded step cap')
            return steps, obs['current']['turn']
        finally:
            battle_finish()
    game()
    barrier.wait(timeout=60)
    start = time.perf_counter()
    games = steps = turns = 0
    while time.perf_counter() - start < seconds:
        n, t = game()
        games += 1
        steps += n
        turns += t
    end = time.perf_counter()
    return dict(pid=os.getpid(), start=start, end=end, games=games, steps=steps,
                turns=turns, rss_mib=psutil.Process().memory_info().rss / 2**20)


if __name__ == '__main__':
    import psutil
    counts = [int(x) for x in sys.argv[1].split(',')] if len(sys.argv) > 1 else [1, 2, 4, 8]
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 8
    results = []
    ctx = mp.get_context('spawn')
    with ctx.Manager() as manager:
        for count in counts:
            barrier = manager.Barrier(count)
            with cf.ProcessPoolExecutor(max_workers=count, mp_context=ctx) as pool:
                fs = [pool.submit(worker, i, barrier, seconds) for i in range(count)]
                rows = [f.result(timeout=90) for f in fs]
            elapsed = max(r['end'] for r in rows) - min(r['start'] for r in rows)
            games = sum(r['games'] for r in rows)
            steps = sum(r['steps'] for r in rows)
            result = dict(workers=count, games=games, elapsed_seconds=round(elapsed, 3),
                          games_per_second=round(games/elapsed, 2),
                          decisions_per_second=round(steps/elapsed, 1),
                          mean_decisions_per_game=round(steps/games, 1),
                          mean_turns_per_game=round(sum(r['turns'] for r in rows)/games, 1),
                          mean_game_latency_ms=round(sum(r['end']-r['start'] for r in rows)/games*1000, 2),
                          worker_rss_total_mib=round(sum(r['rss_mib'] for r in rows), 1),
                          raw_workers=rows)
            results.append(result)
            print(json.dumps({k:v for k,v in result.items() if k != 'raw_workers'}), flush=True)
    report = dict(cpu=platform.processor(), physical_cores=psutil.cpu_count(logical=False),
                  logical_cpus=os.cpu_count(), ram_gib=round(psutil.virtual_memory().total/2**30, 1),
                  python=sys.version, policy='official sample random agent (dataclass conversion included)',
                  deck='official sample deck vs itself', seconds_per_configuration=seconds,
                  excludes='process startup, imports, warmup, Kaggle wrapper, BO3 scheduling, disk replay and model/search',
                  results=results)
    (ROOT / 'research/selfplay-benchmark.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
