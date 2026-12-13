"""Estimate frequency on the already exposed sources before choosing new sizes."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.phantom_followup_counters import extra_counter_plan,recorded_allocations
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.ko_guard_followup_fresh import rows_for
from scripts.prize_followup_audit import STUDY


def census():
    state = read_json(AUTONOMY/'state.json')
    old = state['forward_phases']['DH6_KO_FOLLOWUP']
    rows = rows_for(old)
    if len(rows)!=1024 or old['status']!='archived_no_admission':
        raise ValueError('Old census needs the sealed, retired evolution-line study')
    cards={c['cardId']:c for c in read_json(ROOT/'ptcg_lab/public_cg/metadata.json')['cards']}
    seen=[]
    by_cell=Counter()
    for source in rows:
        seat=source['task']['seat']
        with gzip.open(verify(source['source']),'rt',encoding='utf-8') as file:
            episode=json.load(file)
        roots=list(recorded_allocations(episode,seat,cards))
        cases=[]
        raw=[]
        for root in roots:
            plan=extra_counter_plan(root['view'],cards,root['program'])
            if plan:
                cases.append({'step':root['step'],'recorded_original':root['program'],**plan})
            raw.append(len(root['program'])==root['view']['select']['remainDamageCounter'])
        if cases:
            by_cell[(source['task']['opponent'],seat)]+=1
        seen.append({'task':source['task'],'source':source['source'],'source_trace_sha256':source['source_trace_sha256'],
                     'phantom_roots':len(roots),'complete_recorded_allocations':sum(raw),'cases':cases})
    out=STUDY/'OLD_OPPORTUNITY_CENSUS.json'
    changed=sum(bool(r['cases']) for r in seen)
    atomic_json(out,{'at':utcnow(),'old_study':old['decision'],'scope':'Development only. Count geometrically plausible native action changes after selecting the prior prize mechanism. The archived original actor sequences are only scouting records. Fresh candidate selection will require agreement of independent public-only native mechanical proofs.',
                     'sources':len(rows),'phantom_roots':sum(r['phantom_roots'] for r in seen),
                     'complete_recorded_allocations':sum(r['complete_recorded_allocations'] for r in seen),
                     'changed_sources':changed,'changed_roots':sum(len(r['cases']) for r in seen),
                     'cell_changes':sorted([o,s,n] for (o,s),n in by_cell.items()),'sources_with_opportunity': [r for r in seen if r['cases']]})
    print(ref(out),changed,flush=True)


if __name__=='__main__':
    census()
