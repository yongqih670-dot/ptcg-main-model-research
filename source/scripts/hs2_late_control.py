"""Own the late-hand forecast and separate native gust-target experiment."""
import gzip
import json
import math
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import order
from scripts.hs2_hand_outcome_next import single
from scripts.hs2_hand_outcome_revealed_control import STAGE as PARENT, PRELIMINARY
from scripts.hs2_late_forecast import retrospective_vectors
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB, LOCK, state_for_study

STAGE='HS2_LATE_CURRENT_HAND'
STUDY=AUTONOMY/'activations/HS2-late-current-hand-20261206'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    path=AUTONOMY/'latest-continuation.json'
    data=read_json(path)
    data[STAGE]=phase
    atomic_json(path,data)


def freeze_forecast(state):
    phases=state['forward_phases']
    parent=phases[PARENT]
    if parent['status']!='archived':
        raise ValueError('The parent matched WDL experiment is not sealed')
    verify(parent['decision'])
    original=read_json(verify(parent['protocol']))
    heads=read_json(verify(parent['endpoints']))
    for item in heads['paired_seeds']:
        verify(item['endpoint'])
    old=read_json(verify(parent['inventory']))
    used_ids=set(old['protected_ids'])
    excluded=set(old['protected_public_trajectories'])
    previous_reports=[]
    for key in (PRELIMINARY,PARENT):
        study=phases[key]
        binding=read_json(verify(study['blind_binding']))
        used_ids.update(row['source']['episode_id'] for row in binding['assignments'])
        report=read_json(verify(study['prediction_report']))
        previous_reports.append(study['prediction_report'])
        with gzip.open(verify(report['raw_paired_frames']),'rt',encoding='utf-8') as f:
            excluded.update(json.loads(line)['fingerprint'] for line in f)
    development=read_json(verify(parent['prediction_report']))
    x=retrospective_vectors(verify(development['raw_paired_frames']))
    late,other=x[:,0,:],x[:,1,:]
    influence=[]
    means=[]
    for values in (late,other):
        weight=values[:,4]
        d=(values[:,0]-values[:,1]).sum()/weight.sum()
        influence.append((values[:,0]-values[:,1]-d*weight)/weight.mean())
        means.append(float(d))
    halfwidth=.002
    sds=[float(z.std(ddof=1)) for z in (*influence,influence[0]-influence[1])]
    wanted=max(math.ceil((1.96*s/halfwidth)**2) for s in sds)
    admitted=min(1050,max(900,wanted))
    per_date=math.ceil(admitted/3)
    eligible={}
    pool=[row for row in old['pre_alignment_untouched_zip_member_pool'] if row['episode_id'] not in used_ids]
    for day in ('2026-11-13','2026-11-14','2026-11-15'):
        candidate=[row for row in pool if row['date']==day]
        if len(candidate)<per_date:
            raise ValueError('Insufficient untouched official archives for the fixed classification')
        eligible[day]=sorted(candidate,key=lambda row:order('HS2-late-forecast-fresh-v1',row['episode_id']))[:per_date]
    schedule=[{'part':'blind','source':r,'order':i} for i,r in enumerate(row for seq in eligible.values() for row in seq)]
    if {r['source']['episode_id'] for r in schedule}.intersection(used_ids):
        raise ValueError('Previously opened source is in the fresh dated roster')
    learned=read_json(verify(phases['DH1']['protocol']))
    a=learned['A']
    verify({'path':a['path']+'/model.pt','sha256':a['model_sha256']})
    verify({'path':a['path']+'/deck.csv','sha256':a['files']['deck.csv']})
    STUDY.mkdir(exist_ok=True)
    inventory=STUDY/'SOURCE_INVENTORY.json'
    atomic_json(inventory,{**old,'protected_ids':sorted(used_ids),'protected_public_trajectories':sorted(excluded),
      'previous_forecasts_development_only':previous_reports,'previous_sorting_development_only':parent['sorting_report'],
      'unopened_remaining_by_day':dict(Counter(r['date'] for r in pool)),'selected_fixed_forecast_sources':len(schedule)})
    baseline=dict(state['budget_used'])
    budget=authorize(state,10,14*3600)
    protocol=STUDY/'FORECAST_PREREGISTRATION.json'
    runtime=[ref(ROOT/name) for name in ('scripts/hs2_late_forecast.py','scripts/hs2_late_control.py',
        'scripts/hs2_hand_outcome_revealed_features.py','scripts/hs2_hand_outcome_revealed_fit.py',
        'scripts/hs2_hand_outcome_features.py','ptcg_lab/hs2_hand_outcome_revealed.py','ptcg_lab/hs2_head_dummy.py')
        if name!='ptcg_lab/hs2_head_dummy.py']
    atomic_json(protocol,{'at':utcnow(),'parent_closure':parent['decision'],'inventory':ref(inventory),'endpoints':parent['endpoints'],
        'calibration':original['calibration'],'official_sorting_panel':original['official_sorting_panel'],
        'frozen_A':a,'features_and_forecast_runtime':runtime,'forecast_schedule':schedule,
        'preregistered_primary':'Turn 11+ versus 1–10 in factual WDL. At identical decisions compare off minus truth multiclass Brier; secondary log loss. Preserve original complete BO3 equal weights and stage/frame sampling. Primary late and late-minus-nonlate with whole source/date-stratified paired bootstrap.',
        'prespecified_secondary':'Turns 1–4 and 5–10 separately, unknown 0–2 / 3–5 / 6+, and 11+ plus unknown 6+. Unknown uses current public hand count less publicly recovered identities. Physical acting seats and opponents with at least 20 source BO3 reported descriptively.',
        'sizing':{'development_only_factual_BO3':len(x),'late_and_control_gain':means,'influence_sds_late_control_contrast':sds,
                  'target_95_halfwidth':halfwidth,'derived_sources':wanted,'fixed_sources':len(schedule),
                  'minimum_sources':900,'maximum_sources':1050,'require_eligible_fraction':.90},
        'forecast_practical_Brier_gain':.005,'forecast_zero_band':[-.005,.005],
        'no_adaptive_enrollment_or_model_change':True,'action_followup':'Scope and native mapping admission will be locked separately on old development sources before fresh action sampling.',
        'budget':budget})
    phase={'stage_identity':STAGE,'protocol':ref(protocol),'inventory':ref(inventory),'initial_budget':baseline,'runs':[]}
    state['forward_phases'][STAGE]=phase
    state['budget_used']['new_workspace_artifacts_gib']+=(inventory.stat().st_size+protocol.stat().st_size)/GIB
    publish(state,phase,'forecast_ready','Use the unchanged public and true-hand heads on the locked factual cases')
    print(phase['protocol'],{'fixed_factual_BO3':len(schedule),'per_date':per_date,'required_sizing':wanted},flush=True)
    return phase


def forecast():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'].get(STAGE) or freeze_forecast(state)
        protocol=read_json(verify(phase['protocol']))
        for item in protocol['features_and_forecast_runtime']:
            verify(item)
        if phase['status'] in ('forecast_ready','blind_failed'):
            launch(state,phase,'blind',protocol['forecast_schedule'],
                   'scripts/hs2_hand_outcome_revealed_features.py',5400,publisher=publish)
        if phase['status'] in ('blind_complete','forecast_readout_failed'):
            receipt=launch(state,phase,'forecast_readout',[{'readout':True}],'scripts/hs2_late_forecast.py',1200,
                         {'fore_input':phase['blind']},1,publisher=publish)
            phase['forecast']=single(receipt)['forecast_report']
            publish(state,phase,'forecast_complete','Finish the independently enrolled native tactical test')
            print(phase['forecast'],flush=True)


if __name__=='__main__':
    forecast()
