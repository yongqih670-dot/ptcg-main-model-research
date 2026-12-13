"""Reproduce a sealed certificate without writing to the experiment ledger."""
import argparse
import gzip
import json
import time

from pb2_d_lethal_prove import NativeAudit, origin_at
from pb2_d_lethal_scan import ROOT, SOURCE, STUDY, checked, read_json, reference
from pb2_d_lethal_verify import actor_prefix, compare_tree


def main():
    import psutil
    import torch
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('series_id', type=int)
    parser.add_argument('round', type=int)
    parser.add_argument('turn', type=int)
    parser.add_argument('family', choices=('attack','boss','munk'))
    parser.add_argument('--phase', choices=('DEV','CENSUS'), default='DEV')
    args = parser.parse_args()
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    torch.set_num_threads(1)
    receipt = read_json(STUDY/f'{args.phase}_VERIFIED_CASES_RECEIPT.json')
    identity = args.series_id,args.round,args.turn,args.family
    hit, = [r for r in map(json.loads, checked(receipt['verified_cases']).splitlines())
            if (r['series_id'],r['round'],r['turn'],r['family']) == identity]
    ep = json.loads(gzip.decompress(checked(hit['source'])))
    for key in ('engine','official_engine','model'):
        ref = receipt[key]
        if reference(ROOT/ref['path']) != ref:
            raise ValueError(f'Changed case input {key}')
    plan = read_json(SOURCE/'PREREGISTRATION.json')
    deck = list(map(int,(ROOT/plan['D']['path']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    audit = NativeAudit(ROOT/receipt['engine']['path'])
    original = NativeAudit(ROOT/receipt['official_engine']['path'])
    proof = hit['certificate']
    obs, token = origin_at(ep,hit['task']['seat'],proof['step'])
    matched = actor_prefix(ep,plan,hit['task'],proof['step'],[],time.monotonic()+120)
    result = {}
    for placeholder in (1,167):
        try:
            a, b = (e.root(token,obs,deck,placeholder) for e in (audit,original))
            result[placeholder] = dict(compare_tree(audit,original,a,b,obs,proof['tree']))
        finally:
            audit.end()
            original.end()
    print(json.dumps({'identity':identity,'public_prefix_D_actions_matched':matched,'native_regression':result,
                      'factual_outcome':hit['factual']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
