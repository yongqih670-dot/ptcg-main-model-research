"""Match factual winning-turn classifications against the native TurnEnd event."""
from collections import Counter
import gzip
import json
import time

from pb2_d_lethal_prove import proved_windows
from pb2_d_lethal_scan import ROOT, STUDY, read_json, atomic_json, checked, reference, utcnow


def terminal_markers(episode):
    """Use terminal-derived game numbering. Native visualization rounds restart."""
    frames = episode['steps'][0][0]['visualize']
    began_next = False
    marked_end = set()
    last_turn = None
    for frame in frames:
        cur = frame['current']
        if began_next or last_turn != cur['turn']:
            began_next = False
            marked_end = set()
        last_turn = cur['turn']
        for event in frame.get('logs') or []:
            kind = event['type']
            if kind in (2,'TurnStart'):
                marked_end.clear()
            elif kind in (3,'TurnEnd'):
                marked_end.add(event['playerIndex'])
        if cur['result'] >= 0:
            yield {'terminal_turn':cur['turn'],'winner':cur['result'],'seen_turn_end':sorted(marked_end)}
            began_next = True


def run():
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    start,cpu = time.monotonic(),time.process_time()
    counts = Counter()
    total, checked_series = 0, 0
    entries = []
    policy = read_json(STUDY/'PROTOCOL.json')
    limit = time.monotonic()+min(1800,policy['report_unix']-time.time()-240)
    for phase in ('DEV','CENSUS'):
        ref = read_json(STUDY/f'{phase}_PROOF_V3_RECEIPT.json')
        inputs = map(json.loads, checked(ref['proof_journal']).splitlines())
        for row in inputs:
            windows = [w for w in proved_windows(row) if w['factual']=='D_won_same_turn']
            if not windows:
                continue
            total += len(windows)
            if time.monotonic()>=limit:
                counts['unread_budget'] += len(windows)
                continue
            ep = json.loads(gzip.decompress(checked(row['source'])))
            terminals = list(terminal_markers(ep))
            checked_series += 1
            for w in windows:
                mark = terminals[w['round']-1]
                seat = row['task']['seat']
                if (mark['terminal_turn'],mark['winner']) != (w['turn'],seat):
                    raise ValueError('Factual terminal round, winner or native numeric turn differs')
                if seat in mark['seen_turn_end']:
                    entries.append({**row,'windows':[{**w,'factual':'D_won_later'}],
                                    'original_factual':'D_won_same_turn','reason':'official_TurnEnd_precedes_win',
                                    'split':phase,'factual_terminal':mark})
                    counts['at_turn_end_or_checkup'] += 1
                else:
                    counts['win_within_turn'] += 1
            if checked_series % 128 == 0:
                atomic_json(STUDY/'BOUNDARY_PROGRESS.json',{'at':utcnow(),'checked_series':checked_series,'counts':dict(counts)})
    journal = STUDY/'BOUNDARY_PROOF_V3.jsonl'
    with journal.open('x',encoding='utf-8') as f:
        for item in entries:
            f.write(json.dumps(item,separators=(',',':'))+'\n')
    atomic_json(STUDY/'BOUNDARY_PROOF_V3_RECEIPT.json',{'at':utcnow(),'examined_BO3':checked_series,
        'original_same_numeric_turn_windows':total,'counts':dict(counts),'proof_journal':reference(journal),
        'runtime':reference(ROOT/'scripts/pb2_d_lethal_boundary.py'),
        'wall_seconds':time.monotonic()-start,'process_cpu_seconds':time.process_time()-cpu,'gpu_seconds':0})


if __name__ == '__main__':
    run()
