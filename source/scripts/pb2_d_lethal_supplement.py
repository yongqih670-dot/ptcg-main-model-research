"""Spend one bounded extra wave on previously capped factual nonwins."""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
import time

from pb2_d_lethal_prove import NativeAudit, certificate_probe, load_cases
from pb2_d_lethal_scan import ROOT, STUDY, checked, read_json, reference, atomic_json, utcnow


def run():
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    start, cpu = time.monotonic(), time.process_time()
    study = read_json(STUDY/'PROTOCOL.json')
    supplement = read_json(STUDY/'SUPPLEMENT_PROTOCOL.json')
    if reference(Path(__file__).resolve()) != supplement['runtime']:
        raise ValueError('Supplemental coverage worker changed')
    primary = read_json(STUDY/'CENSUS_PROOF_V3_RECEIPT.json')
    budget = dict(study['budget'])
    budget['proof_max_native_nodes_per_root'] = supplement['nodes_per_root']
    wave = min(supplement['wall_seconds_max'], budget['proof_total_wall_seconds']-primary['wall_seconds'],
               study['report_unix']-time.time()-600)
    if wave <= 0:
        raise ValueError('Time remaining is insufficient for the supplement')
    deadline = start+wave
    binding = primary['engine']
    if reference(ROOT/binding['path']) != binding:
        raise ValueError('Proof library differs from the primary census')
    native = NativeAudit(ROOT/binding['path'])
    original, cases = load_cases('CENSUS')
    deck = list(map(int,(ROOT/original['D']['path']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    scan = {row['series_id']:(row, original) for row, original in cases}
    ledger = [json.loads(line) for line in checked(primary['proof_journal']).splitlines()]
    assignments = []
    for proof in ledger:
        sid = proof['series_id']
        scanned, source = scan[sid]
        eligible = {(w['round'],w['turn']): w for w in scanned.get('windows',())}
        windows = []
        for w in proof['windows']:
            statuses = {f: r['status'] for f,r in w['family_statuses'].items()}
            unknown = {f for f, status in statuses.items() if status=='uncovered'}
            if (w['factual'] not in ('D_lost_game','D_drew_game') or 'proved' in statuses.values()
                or not unknown or not w['unknown'].get('nodes')):
                continue
            original_window = eligible[w['round'],w['turn']]
            selected = [{**r,'offer':{f:x for f,x in r['offer'].items() if f in unknown}}
                        for r in original_window['roots']]
            windows.append({**original_window,'roots':[r for r in selected if r['offer']]})
        if windows:
            assignments.append((proof,source,windows))
    comparisons = Counter()
    path = STUDY/'SUPPLEMENT_PROOF_V3.jsonl'
    processed = 0
    scheduled = len(assignments)
    with path.open('x',encoding='utf-8') as out:
        for proof, source, windows in assignments:
            if time.monotonic()>=deadline or shutil.disk_usage(ROOT).free<20*2**30:
                break
            ep = json.loads(gzip.decompress(checked(source['source'])))
            reports = []
            early = False
            for w in windows:
                try:
                    report = certificate_probe(native,study,budget,ep,source['task']['seat'],w,deck,deadline)
                except TimeoutError:
                    early = True
                    break
                reports.append(report)
                statuses = {r['status'] for r in report['family_statuses'].values()}
                cls = 'proved' if 'proved' in statuses else 'uncovered' if 'uncovered' in statuses else 'no_win_in_scoped_search'
                comparisons.update([cls])
                comparisons['native_calls'] += report['native_calls']
            out.write(json.dumps({**proof,'windows':reports},separators=(',',':'))+'\n')
            processed += not early
            if processed % 16 == 0 or early or processed == scheduled:
                out.flush()
                atomic_json(STUDY/'SUPPLEMENT_PROGRESS.json',{'at':utcnow(),'processed':processed,'scheduled':scheduled,
                    'window_counts':dict(comparisons),'wall_seconds':time.monotonic()-start})
            if early:
                break
    stamp = {'at':utcnow(),'primary_receipt':reference(STUDY/'CENSUS_PROOF_V3_RECEIPT.json'),'engine':binding,
             'proof_journal':reference(path),'protocol':reference(STUDY/'SUPPLEMENT_PROTOCOL.json'),
             'runtime':reference(Path(__file__).resolve()),'wall_seconds':time.monotonic()-start,
             'process_cpu_seconds':time.process_time()-cpu,'gpu_job_wall_seconds':0,
             'scheduled_sources':scheduled,'processed_sources':processed,'window_counts':dict(comparisons),
             'scheduled_windows':sum(len(w) for _,_,w in assignments),'fully_rescanned':processed==scheduled}
    atomic_json(STUDY/'SUPPLEMENT_PROOF_V3_RECEIPT.json',stamp)


if __name__ == '__main__':
    run()
