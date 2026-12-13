"""Lock old visible last-color frequency before opening new complete BO3."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.phantom_active_energy import scan_manual_choices
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.phantom_energy_diagnostic import STUDY
from scripts.phantom_followup_control import STAGE as PARENT_STAGE,rows


def run():
    s=read_json(AUTONOMY/'state.json')
    old=s['forward_phases'][PARENT_STAGE]
    counts=Counter()
    cells=Counter()
    selected=[]
    for row in rows(old,'survey'):
        task=row['task']
        with gzip.open(verify(row['source']),'rt',encoding='utf-8') as f:
            values=scan_manual_choices(json.load(f),task['seat'])
        counts.update(BO3=1,manual_attach=values['manual_attach'],in_scope=values['in_scope'],
                      changed_roots=len(values['opportunities']),changed_sources=bool(values['opportunities']))
        if values['opportunities']:
            cells[task['opponent'],task['seat']]+=1
            selected.append({**{k:row[k] for k in ('task','source','source_trace_sha256')},**values})
    out=STUDY/'ACTIVE_ENERGY_OLD_CENSUS.json'
    atomic_json(out,{'at':utcnow(),'outcome_free_scope_measurement':True,'old_sources':old['decision'],
        'six_case_replay':ref(STUDY/'SIX_NATIVE_REPLAYS.json'),'backup_geometry':ref(STUDY/'OLD_ATTACHMENT_CENSUS.json'),
        'rule':'Only redirect an already selected basic hand attachment when a legal basic attachment pays the final missing color on a currently active, already evolved Dragapult ex. Prefer keeping the same energy card. Avoid repeating the earlier attach-first or attack-later order rules.',
        'runtime':[ref(Path(__file__).resolve()),ref(ROOT/'ptcg_lab/phantom_active_energy.py')],
        'counts':counts,'cells':sorted([o,s,n] for (o,s),n in cells.items()),'sources_with_opportunity':selected})
    print(ref(out),counts,flush=True)


if __name__=='__main__':
    run()
