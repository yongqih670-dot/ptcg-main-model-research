"""Register a two-current-hand native counterfactual study on early decisions."""
from collections import Counter,defaultdict
import gzip
import json
import math
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs2_early_decomposition import report
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import order
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_late_control import STAGE as PARENT
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB,LOCK,state_for_study

STAGE='HS2_EARLY_CURRENT_HAND_COUNTERFACTUAL'
STUDY=AUTONOMY/'activations/HS2-early-current-hand-counterfactual-20261206'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    path=AUTONOMY/'latest-continuation.json'
    data=read_json(path)
    data[STAGE]=phase
    atomic_json(path,data)


def book(state,*paths):
    state['budget_used']['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in paths)/GIB


def freeze_decomposition(state):
    old=state['forward_phases'][PARENT]
    if old['status']!='archived':
        raise ValueError('The prior late forecast and its tactical test must be sealed')
    verify(old['decision'])
    pred=read_json(verify(old['forecast']))
    source=read_json(verify(old['protocol']))
    STUDY.mkdir(exist_ok=True)
    initial=dict(state['budget_used'])
    budget=authorize(state,12,24*3600)
    path=STUDY/'DEVELOPMENT_BINDING.json'
    atomic_json(path,{'at':utcnow(),'previous_closure':old['decision'],'prior_forecast':old['forecast'],
        'candidate_development_only':old['survey'],'old_late_forecast_binding':old['protocol'],
        'states_and_frame_ids':pred['raw_paired_forecasts'],'endpoints':source['endpoints'],
        'calibration':source['calibration'],'official_sorting_panel':source['official_sorting_panel'],
        'frozen_A':source['frozen_A'],'existing_budget':budget,
        'scope':'Turns 1–10 only. Join by official EpisodeId/step/physical seat and exact canonical actor-visible SHA. Complete source/date paired bootstrap. The menu breakdown and factual subsequent action are purely retrospective; neither future action nor old effect size is a fresh root trigger.',
        'runtime':[ref(ROOT/name) for name in ('scripts/hs2_early_decomposition.py','scripts/hs2_late_forecast.py')]})
    phase={'stage_identity':STAGE,'protocol':ref(path),'dev_binding':ref(path),'runs':[],'initial_budget':initial}
    state['forward_phases'][STAGE]=phase
    book(state,path)
    publish(state,phase,'development_ready','Verify the archived scoring frames against the original public menu')
    print(phase['dev_binding'],flush=True)
    return phase


def decompose(state,phase):
    p=read_json(verify(phase['dev_binding']))
    prior=read_json(verify(p['old_late_forecast_binding']))
    roster={r['source']['episode_id']:r['source'] for r in prior['forecast_schedule']}
    with gzip.open(verify(p['states_and_frame_ids']),'rt',encoding='utf-8') as handle:
        assignments=[{'source':roster[row['id']],'frames':[f for f in row['frames'] if 1<=f['turn']<=10]}
                     for row in map(json.loads,handle)]
    if len(assignments)!=900 or sum(len(a['frames']) for a in assignments)!=17215:
        raise ValueError('The previously scored whole-source early cohort differs')
    launch(state,phase,'development',assignments,'scripts/hs2_early_decomposition.py',5400,publisher=publish)
    results=read_lanes(phase['development'])
    if (len({r['episode_id'] for r in results})!=900
            or sum(r['all_frames_visible_sha_verified'] for r in results)!=17215):
        raise ValueError('Not all original early WDL label frames passed the fixed SHA join')
    estimates=report(results)
    path=STUDY/'EARLY_WDL_DECOMPOSITION.json'
    atomic_json(path,{'at':utcnow(),'binding':phase['dev_binding'],'native_original_join_receipt':phase['development'],
                     'unique_complete_BO3':900,'exact_actor_public_frame_SHA_matches':17215,
                     'exploratory_menu_and_realized_action_breakdown':estimates,
                     'caveat':'Original whole-BO3/date weights. Groups overlap and intervals have no multiplicity adjustment. Realized actions classify factual forecasting only.'})
    phase['decomposition']=ref(path)
    book(state,path)
    publish(state,phase,'development_reported','Use only old native menus to lock one measurable early decision family')
    print(phase['decomposition'],{k:(x['frames'],x['Brier_gain'],x['fraction_all_early_Brier_gain'])
          for k,x in estimates.items()},flush=True)


def control():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'].get(STAGE) or freeze_decomposition(state)
        if phase['status'] in ('development_ready','development_failed'):
            decompose(state,phase)


if __name__=='__main__':
    control()
