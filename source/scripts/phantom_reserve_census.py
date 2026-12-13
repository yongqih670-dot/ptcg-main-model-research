"""Count candidate target changes in closed development sources."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.phantom_reserve_energy import ATTACH,choose_reserve,has_phantom
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.phantom_energy_diagnostic import STUDY
from scripts.phantom_followup_control import STAGE as PARENT_STAGE,rows as old_rows


def scan(episode,seat):
    steps=episode['steps']
    manual=0
    active_ready=0
    hits=[]
    for i,nodes in enumerate(steps[:-1]):
        node=nodes[seat]
        if node['status']!='ACTIVE' or not node['observation']:
            continue
        view=node['observation']
        menu=view.get('select')
        if not menu or menu['context']!=0:
            continue
        selected=steps[i+1][seat]['action']
        if isinstance(selected,dict):
            selected=selected['action']
        if not selected or len(selected)!=1 or menu['option'][selected[0]]['type']!=ATTACH:
            continue
        manual+=1
        own=view['current']['players'][seat]
        if any(has_phantom(a) for a in own['active']):
            active_ready+=1
        alternative=choose_reserve(view,selected)
        if alternative:
            hits.append({'step':i,'base':selected,'alternative':alternative})
    return {'manual_attach':manual,'manual_attach_with_phantom_active':active_ready,'opportunities':hits}


def run():
    state=read_json(AUTONOMY/'state.json')
    prior=state['forward_phases'][PARENT_STAGE]
    if prior['status']!='archived_no_admission':
        raise ValueError('Previous line must already be closed')
    candidates=[]
    count=Counter()
    distribution=Counter()
    for row in old_rows(prior,'survey'):
        t=row['task']
        with gzip.open(verify(row['source']),'rt',encoding='utf-8') as file:
            result=scan(json.load(file),t['seat'])
        count['BO3']+=1
        count['manual_attach']+=result['manual_attach']
        count['manual_attach_with_phantom_active']+=result['manual_attach_with_phantom_active']
        if result['opportunities']:
            count['changed_sources']+=1
            count['changed_roots']+=len(result['opportunities'])
            distribution[t['opponent'],t['seat']]+=1
            candidates.append({**{k:row[k] for k in ('task','source','source_trace_sha256')},**result})
    out=STUDY/'OLD_ATTACHMENT_CENSUS.json'
    atomic_json(out,{'at':utcnow(),'previous_retired_study':prior['decision'],
                     'scope':'Old full-source geometry census only. Original manual attachment and legal options in each own prompt. No current hidden opponent hand, outcome, or future step enters the candidate test.',
                     'runtime':[ref(Path(__file__).resolve()),ref(ROOT/'ptcg_lab/phantom_reserve_energy.py')],
                     'counts':count,'source_cells':sorted([o,s,k] for (o,s),k in distribution.items()),'changed_source_rows':candidates})
    print(ref(out),count,flush=True)


if __name__=='__main__':
    run()
