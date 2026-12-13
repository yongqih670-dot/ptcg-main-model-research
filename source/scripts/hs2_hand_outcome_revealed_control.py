"""Complete the disjoint repeat that matches access to publicly revealed cards."""
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts import hs2_hand_outcome_sort_control as sort_readout
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import STAGE as PRELIMINARY
from scripts.hs2_hand_outcome_next import single
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB, LOCK, state_for_study

STAGE='HS2_CURRENT_HAND_REVEALED'
STUDY=AUTONOMY/'activations/HS2-current-hand-revealed-20261206'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    path=AUTONOMY/'latest-continuation.json'
    pointer=read_json(path)
    pointer[STAGE]=phase
    atomic_json(path,pointer)


def freeze(state):
    earlier=state['forward_phases'][PRELIMINARY]
    if earlier['status'] not in ('sorting_complete_reported','archived_preliminary','archived'):
        raise ValueError('Wait for the registered preceding study to reach its terminal state')
    STUDY.mkdir(exist_ok=True)
    original_protocol=read_json(verify(earlier['protocol']))
    original_inv=read_json(verify(earlier['inventory']))
    report=read_json(verify(earlier['prediction_report']))
    fingerprints=set(original_inv['protected_public_trajectories'])
    with gzip.open(verify(report['raw_paired_frames']),'rt',encoding='utf-8') as stream:
        fingerprints.update(json.loads(s)['fingerprint'] for s in stream)
    proof=read_json(STUDY/'ACTION_CORRECTION_BEFORE_RESULTS.json')
    if proof['original_frozen_action_binding']!=earlier['sorting_binding']:
        raise ValueError('The action correction was not fixed against the original blind ranking binding')
    inventory=STUDY/'SOURCE_INVENTORY.json'
    atomic_json(inventory,{**original_inv,'protected_public_trajectories':sorted(fingerprints),
                'parent_original_inventory':earlier['inventory'],'prior_opened_forecast':earlier['prediction_report'],
                'prior_opened_sorting':earlier['sorting_report']})
    runtime=[ref(ROOT/n) for n in (
      'ptcg_lab/hs2_hand_outcome.py','ptcg_lab/hs2_hand_outcome_revealed.py','ptcg_lab/hand_belief.py',
      'scripts/hs2_hand_outcome_features.py','scripts/hs2_hand_outcome_fit.py','scripts/hs2_hand_outcome_report.py',
      'scripts/hs2_hand_outcome_sort.py','scripts/hs2_hand_outcome_sort_control.py',
      'scripts/hs2_hand_outcome_revealed_features.py','scripts/hs2_hand_outcome_revealed_fit.py',
      'scripts/hs2_hand_outcome_revealed_report.py','scripts/hs2_hand_outcome_revealed_sort.py',
      'scripts/hs2_hand_outcome_revealed_control.py')]
    initial=dict(state['budget_used'])
    budget=authorize(state,7,12*3600)
    plan=STUDY/'PREREGISTRATION.json'
    forecast={**original_protocol['prediction'],'architecture':original_protocol['prediction']['architecture']+
            ' A second, shared 48-wide projection reads a histogram of opponent identities currently known from chronological actor-visible logs. It is identical for both arms and is added to their masked or privileged projection before the matched residual fusion.'}
    atomic_json(plan,{**original_protocol,'at':utcnow(),'inventory':ref(inventory),'feature_runtime':runtime,
         'preliminary_protocol':earlier['protocol'],'preliminary_blind_binding':earlier['blind_binding'],
         'preliminary_forecast':earlier['prediction_report'],'preliminary_action_binding':earlier['sorting_binding'],
         'preliminary_sorting':earlier['sorting_report'],'action_reuse_precommit':ref(STUDY/'ACTION_CORRECTION_BEFORE_RESULTS.json'),
         'predeclared_analysis_status':'Primary correction for common public revealed-card information. Historical initial test is retained as a preliminary current-state-only comparison.',
         'prediction':forecast,'budget':budget})
    phase={'stage_identity':STAGE,'protocol':ref(plan),'inventory':ref(inventory),'initial_budget':initial,'runs':[],
           'preliminary_stage':PRELIMINARY}
    state['forward_phases'][STAGE]=phase
    state['budget_used']['new_workspace_artifacts_gib']+=(plan.stat().st_size+inventory.stat().st_size+
                (STUDY/'ACTION_CORRECTION_BEFORE_RESULTS.json').stat().st_size)/GIB
    publish(state,phase,'features_ready','Use shared historical public revealed-card information on both arms')
    print(phase['protocol'],flush=True)
    return phase


def action_plan(state,phase):
    prior=state['forward_phases'][PRELIMINARY]
    plan=read_json(verify(prior['sorting_binding']))
    p=read_json(verify(phase['protocol']))
    path=STUDY/'ACTION_BINDING.json'
    atomic_json(path,{**plan,'at':utcnow(),'protocol':phase['protocol'],'endpoints':phase['endpoints'],
         'runtime':p['feature_runtime']+plan['runtime'],'archived_independent_source_results':prior['sorting'],
         'prediction_blind':phase['prediction_report'],'prior_independent_ranking':prior['sorting_report'],
         'condition_addendum':'Use the same chronological public revealed cards on both heads before the leaf. The stipulated hand-neutral basic attachment keeps those identities unchanged.'})
    phase['sorting_binding']=ref(path)
    state['budget_used']['new_workspace_artifacts_gib']+=path.stat().st_size/GIB
    publish(state,phase,'sorting_bound','Run the separately locked balanced native ranking')
    print(phase['sorting_binding'],{'independent_native_sources':len(plan['tasks']),'terminal_court_reused':True},flush=True)


def run(state,phase,mode,assignments,file,limit,extra=None,width=None):
    result=launch(state,phase,mode,assignments,'scripts/'+file,limit,extra,width,publisher=publish)
    return result


def control():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'].get(STAGE) or freeze(state)
        p=read_json(verify(phase['protocol']))
        for item in p['feature_runtime']:
            verify(item)
        if phase['status'] in ('features_ready','features_failed'):
            inv=read_json(verify(phase['inventory']))
            sources=[(part,s) for part in ('train','validation') for s in inv['same_rows_to_both_arms'][part]]
            tasks=[{'part':part,'source':s,'order':i} for i,(part,s) in enumerate(sources)]
            run(state,phase,'features',tasks,'hs2_hand_outcome_revealed_features.py',10800)
        if phase['status'] in ('features_complete','fit_failed'):
            extra={'features':phase['features'],'metrics_runtime':p['feature_runtime']}
            run(state,phase,'fit',[{'matched_fit':True}],'hs2_hand_outcome_revealed_fit.py',3600,extra,1)
        if phase['status'] in ('fit_complete','blind_failed'):
            result=single(phase['fit'])
            binding=read_json(verify(result['blind_binding']))
            if binding['endpoint_ref']!=result['endpoints'] or binding['unblinded_sources']:
                raise ValueError('Invalid forward binding on the corrected blind roster')
            phase.update(endpoints=result['endpoints'],blind_binding=result['blind_binding'])
            publish(state,phase,'blind_ready','Open the second disjoint official archive roster once')
            print(result,flush=True)
            run(state,phase,'blind',binding['assignments'],'hs2_hand_outcome_revealed_features.py',5400)
        if phase['status'] in ('blind_complete','prediction_readout_failed'):
            extra={k:phase[k] for k in ('blind_binding','blind')}
            readout=run(state,phase,'prediction_readout',[{'only_opening':True}],'hs2_hand_outcome_revealed_report.py',1200,extra,1)
            details=single(readout)
            phase.update(prediction_report=details['prediction_report'],public_revealed_audit=details['public_revealed_audit'])
            publish(state,phase,'prediction_complete','Keep the calibrated action test independent of the corrected forecast')
            print(phase['prediction_report'],flush=True)
        if phase['status']=='prediction_complete':
            action_plan(state,phase)
        if phase['status'] in ('sorting_bound','sorting_smoke_failed'):
            action=read_json(verify(phase['sorting_binding']))
            run(state,phase,'sorting_smoke',action['smoke_old_only'],'hs2_hand_outcome_revealed_sort.py',4500,
                {'sorting_binding':phase['sorting_binding']})
        if phase['status'] in ('sorting_smoke_complete','sorting_failed'):
            smoke=sort_readout.read_lanes(phase['sorting_smoke'])
            ok=sum(bool(r.get('conditions',{}).get('factual',{}).get('terminal_banks')) for r in smoke)
            if not ok:
                raise ValueError('The common revealed-hand leaf has no exact factual terminal pilot')
            action=read_json(verify(phase['sorting_binding']))
            print({'old_native_supported_roots':ok,'balanced_fresh_BO3':len(action['tasks'])},flush=True)
            archived=sort_readout.read_lanes(action['archived_independent_source_results'])
            run(state,phase,'sorting',archived,'hs2_hand_outcome_revealed_sort.py',5400,
                {'sorting_binding':phase['sorting_binding']})
        if phase['status']=='sorting_complete':
            sort_readout.STUDY=STUDY
            sort_readout.publish=publish
            sort_readout.review(state,phase)


if __name__=='__main__':
    control()
