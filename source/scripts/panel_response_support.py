"""Read-only local provenance diagnosis for already-scored missing roots."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.panel_response_analysis import choose_rows,summarize
from scripts.panel_response_setup import STUDY,publish
from scripts.panel_response_worker import source_context
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK,idle


def inspect_missing(source,root,runtime,prior):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.hand_belief import public_zones

    path=verify(source['source'])
    with gzip.open(path,'rt',encoding='utf-8') as stream:episode=json.load(stream)
    aligned,_,_,frames,history=source_context(episode,source['source']['sha256']); task=source['task']; who=task['seat']
    player=DirectHandAgent(runtime,who,task)
    for actor,target in aligned:
        if actor['seat']!=who:continue
        obs=actor['observation']; fact=frames[target['visual_index']+1]['selected']; got=player.choose(obs)
        if fact!=got:raise ValueError('Missing-label forensic replay left frozen DH1 chronology')
        if actor['step']==root['step']:break
    else:raise ValueError('The unsupported source root was not replayable')
    belief=player.tracker._pf1_belief; public=obs['current']; ours=public['players'][who];their=public['players'][1-who]
    constraints=belief.public_constraints(obs,player.deck); proposal=prior.proposal(belief,obs,player.deck)
    truth=Counter(target['opponent_hand']); known=Counter(belief.hand.values()); seen=Counter(belief.seen.values());
    exact_other=Counter(next(action for _,seat,o,action in history if seat==1-who and o['select'] is None));
    catalog_missing=set(seen)-prior.catalog; compatible_known_miss=(known-truth).total()
    output={'source':source['source'],'slot':task['id'],'opponent':task['opponent'],'seat':who,'step':root['step'],
        'round':actor['round'],'proposed_joint_world_exists':proposal is not None,'same_public_constraints_exist':constraints is not None,
        'fact_label':root['factual'],'seen_excess_against_original_frozen_list_offline':(seen-exact_other).total(),
        'known_hand_multiset_excess_against_factual_current_hand_offline':compatible_known_miss,
        'observed_non_catalog_ids':len(catalog_missing),'public_context':obs['select']['context']}
    if constraints is None:
        visible=Counter(public_zones(obs,who,True).values()); reserve=Counter(player.deck)-visible
        output.update(primary_failure='learner_public_inventory_does_not_close',
            own_registered_list_excess=(visible-Counter(player.deck)).total(),own_hidden_balance_residual=reserve.total()-ours['deckCount']-sum(c is None for c in ours['prize']))
    elif proposal is None:
        positions=sum(constraints['sizes']); expected=60-constraints['required'].total()
        grouped={group:sum(max(constraints['required'][k],constraints['observed'][k]) for k in ids) for group,ids in prior.groups.items()}
        conflicts=sum(v>(60 if g[0]=='energy' else 1 if g[0]=='ace' else 4) for g,v in grouped.items())
        if positions!=expected or min(constraints['sizes'])<0:reason='opponent_public_zone_inventory_does_not_close'
        elif not prior.basic.intersection(constraints['observed']):reason='no_observed_basic_pokemon'
        elif catalog_missing:reason='observed_card_missing_in_catalog'
        elif conflicts:reason='seen_card_history_exceeds_legal_copy_limits'
        else:reason='no_positive_joint_deck_completion_mass'
        output.update(primary_failure=reason,opponent_hidden_balance_residual=positions-expected,observed_card_group_copy_conflicts=conflicts)
    elif compatible_known_miss:
        output['primary_failure']='known_hand_tracker_disagrees_with_current_native_hand'
    else:
        assert proposal.condition(target['opponent_hand']) is None
        output['primary_failure']='true_hand_has_no_positive_joint_completion_mass'
    return output


def archive():
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
    start=time.monotonic();torch.set_num_threads(1)
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state);h=state['forward_phases']['DH3']
        if h['status']!='closed_calibration_gate':raise ValueError('Only previously scored roots can enter the forensic audit')
        final=read_json(verify(h['blind_review'])); provisional,rows=choose_rows(state,'blind');contract=read_json(verify(h['protocol']));
        if provisional!=final['registered_runs'] or any(final['frozen_gate'][key] for key in ('equivalence','Brier_improvement_both')):
            raise ValueError('The archived calibration decision does not identify the missing-root analysis')
        cfg=read_json(verify(contract['DH1_protocol'])); decks=read_json(verify(cfg['training_prior']))['decks']; meta=read_json(verify(cfg['card_metadata']))
        prior=PublicDeckPrior(meta['cards'],[x['cards'] for x in decks]);runtime=DirectHandRuntime(ROOT,read_json(verify(contract['official_formal_binding'])))
        missing=[(row,root) for row in rows for root in row['roots'] if root.get('unavailable_reason')=='frozen_joint_prior_no_support']
        completed=[row for row in rows if row['roots'] and all(len(r.get('worlds',[]))==8 and all(
            all(w['outcomes'].get(arm,{}).get('risk') is not None for arm in ('old','learned','panel')) for w in r['worlds']) for r in row['roots'])]
        unscored=[inspect_missing(row,root,runtime,prior) for row,root in missing]
        conditions=dict(Counter(v['primary_failure'] for v in unscored)); eligible=summarize(completed,'blind')
        path=STUDY/'SUPPORT_DIAGNOSIS.json'
        atomic_json(path,{'at':utcnow(),'analysis_source':ref(Path(__file__).resolve()),'original_calibration':h['blind_review'],
            'measured_nine_uncovered':unscored,'counts':conditions,'complete_bank_only_descriptive_sensitivity':eligible,
            'diagnostic_truth_role':'Offline identification of support failure only. No reweighted predictions, sample replacements or updates.'})
        elapsed=time.monotonic()-start
        state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        state['budget_used']['new_workspace_artifacts_gib']+=path.stat().st_size/2**30
        closure=STUDY/'FINAL_DECISION.json';delta={k:v-h['baseline_budget_used'].get(k,0) for k,v in state['budget_used'].items() if type(v) in (float,int)}
        atomic_json(closure,{'at':utcnow(),'classification':'inconclusive_at_frozen_calibration_gate','preregistration':h['protocol'],
            'development':h['development_review'],'blind':h['blind_review'],'blind_binding':h['blind_protocol'],'support_diagnosis':ref(path),
            'runs':h['runs'],'cost':delta,'training_steps':0,'action_stage_sources_opened':0,'formal_BO3':0,
            'reason':'Exact opponent recovery improves the point estimates. Accounting for unsupported source worlds under the fixed bounds leaves the equivalence lower endpoint below -0.15 and both Brier improvement intervals crossing zero. Unsupported roots remain part of the original diagnosis. Candidate rankings remain unqualified.',
            'next_test_if_authorized':'Fix the demonstrated bottleneck in legal joint hand/deck support and freeze an entirely new source evaluation before using these simulated terminal labels for action training.'})
        h.update(closure=ref(closure),support=ref(path))
        state['budget_used']['new_workspace_artifacts_gib']+=closure.stat().st_size/2**30
        publish(state,h,'closed_calibration_gate','Exact panel improvement archived; conservative equivalence and Brier advancement gates not met')
        print(json.dumps({'closure':h['closure'],'support':h['support'],'unavailable':len(missing),'causes':conditions,
                          'CPU_seconds':elapsed,'cost':delta}),flush=True)


if __name__=='__main__':archive()
