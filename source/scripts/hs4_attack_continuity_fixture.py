"""Run the exact follow-through event/energy measurement on an already opened source."""
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs4_attack_continuity import energy_shortfall
from ptcg_lab.hs4_attack_continuity_events import lineage
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_control import STUDY
from scripts.hs4_attack_continuity_worker import census_source,score_source
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref,verify


def main():
    start=time.monotonic(); torch.set_num_threads(1)
    cfg=read_json(STUDY/'DEVELOPMENT_PROTOCOL.json'); prior=read_json(verify(cfg['inventory']))['development_only'][1]
    m=read_json(verify(prior['official'])); schedule=read_json(verify(read_json(verify(m['source_manifest']))['schedule']))
    roster=read_json(verify(cfg['source_roster'])); assets=load_models(cfg,roster,roster['windows_native']); engine=assets[2]
    assert energy_shortfall((5,7),(11,))==1 and energy_shortfall((2,7),(10,11))==0
    assert energy_shortfall((0,0),(2,7))==0 and energy_shortfall((4,),(3,))==1
    assert lineage({'serial':90,'preEvolution':[{'serial':42},None]})==(90,42) and lineage(None)==()
    subject=read_json(verify(prior['panel']))['subjects'][0]
    with ZipFile(verify(m['source_archive'])) as archive:
        case=census_source(archive,subject,set(),engine.cards,engine.attacks,cfg['cohorts']['fold_seed'],'already_open')
        result=score_source(archive,case,roster,assets,{**cfg['native'],'mechanics_worlds':2,'terminal_worlds':2},
                            cfg['analysis']['practical_damage'],schedule['policy_seed'],[],lambda: None)
    if (result['status']!='complete' or result['A_parity_calls']<=0
            or any(w['status']!='complete' for phase in ('mechanics','scores') for judge in ('old','rule') for w in result[phase][judge])):
        raise ValueError('Fixture has incomplete baseline or alternate evidence')
    target=STUDY/'MEASUREMENT_LINEAGE_FIXTURE.json'
    if target.exists():
        raise FileExistsError(target)
    atomic_json(target,{'at':utcnow(),'archive_scope':'One already-opened source. No science or new source credit.','source':result['source_SHA256'],
        'A_parity_calls':result['A_parity_calls'],'trace':result,'elapsed_cpu_seconds':time.monotonic()-start,
        'runtime':[ref(ROOT/x) for x in ('scripts/hs4_attack_continuity_worker.py','ptcg_lab/hs4_attack_continuity.py',
                                       'ptcg_lab/hs4_attack_continuity_events.py')]})
    print(json.dumps({'receipt':ref(target),'parity':result['A_parity_calls'],'factual_next':result['fact_A']['next_own_status']}),flush=True)


if __name__=='__main__':
    main()
