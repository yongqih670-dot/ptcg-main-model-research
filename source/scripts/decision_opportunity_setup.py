"""Register DH2, verify DH1, and enumerate replay containers before scoring."""
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle

STUDY=AUTONOMY/'activations/DH2-decision-opportunity-20261202'
CREATED=1796196156


def register():
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state)
        previous=state['forward_phases']['DH1']; hs4=state['forward_phases']['HS4']
        if previous['status']!='complete' or previous['goal']['status']!='complete' or 'DH2' in state['forward_phases']:
            raise ValueError('Verify the sealed DH1 endpoint and a single new DH2 registration')
        final=read_json(verify(previous['final_result'])); verify(previous['goal_completion_receipt']); verify(previous['endpoint'])
        formal=read_json(verify(previous['formal_binding'])); verify(formal['engine']); verify(previous['protocol'])
        if (final['arm']['off']['wins'],final['arm']['truth']['wins'],final['formal_unique_traces'])!=(3777,3731,16800):
            raise ValueError('Wrong completed DH1 comparison')
        old=read_json(verify(hs4['attackcontinuity']['protocol'])); roster=read_json(verify(old['source_roster']))
        engine=roster['windows_native']; verify(engine)
        schedule=read_json(verify(formal['schedule'])); formal_root=verify(previous['formal_binding']).parent/'formal/slots'
        tasks=[]
        for task in schedule['tasks']:
            if task['replicate']!=0:
                continue
            folder=formal_root/f'{task["schedule_slot"]:05d}'
            accepted=read_json(folder/'ACCEPTED.json'); result=verify(accepted['native_result']); row=read_json(result)
            native_rows=sorted(result.parent.parent.glob('episode-*.json.gz'))
            if len(native_rows)!=1 or row['statuses']!=['DONE','DONE']:
                raise ValueError('Expected the preserved official DH1 source example')
            tasks.append({'task':task,'source':ref(native_rows[0]),'native_result':accepted['native_result'],
                          'rewards':row['rewards'],'games':row['games'],
                          'DH1_trace_sha256':row['policy_diagnostics'][task['seat']][0]['actor_trace_sha256']})
        if len(tasks)!=48 or len({task['source']['sha256'] for task in tasks})!=48:
            raise ValueError('The formal development-only replay archive differs from the sealed schedule')
        baseline=dict(state['budget_used']); budget=authorize(state,4,4*3600)
        STUDY.mkdir()
        inventory=STUDY/'SOURCE_INVENTORY.json'
        totals=Counter(item['task']['mode'] for item in tasks)
        atomic_json(inventory,{'at':utcnow(),'historical_formal_BO3':16800,'saved_complete_formal_replay_containers':48,
            'containers_by_mode':dict(totals),'formal_other_slots_score_only':16752,'archived_training_BO3':3072,
            'training_trace_schema':'learner prompts and PPO input, no native opaque token or full opposing action trace',
            'formal_full_examples_development_only':tasks,'training_sources':final['original_source_ledgers'][0],
            'outside_expert':{'admitted_sources':0,'alternative':'frozen original A with exact memory and a public tactical rule'},
            'side_probe_historical_development_reference':{'BO3':152,'same_prompt_first_pick_pairs':8487,'changed':1},
            'eligibility_pending':'Exact opaque token, full native observation, complete-action replay and terminal calibration checked in a bounded development probe.'})
        protocol=STUDY/'DIAGNOSTIC_PREREGISTRATION.json'
        atomic_json(protocol,{'at':utcnow(),'goal_created':CREATED,'controller':OWNER,'authority_source_thread':'00000000-0000-0000-0000-f0fa2d08f80e',
            'DH1_closure':previous['goal_completion_receipt'],'DH1_formal_binding':previous['formal_binding'],
            'frozen_DH1_off':previous['endpoint'],'frozen_A':read_json(verify(previous['protocol']))['A'],
            'inventory':ref(inventory),'native_paired_engine':engine,'historical_judge_comparison':hs4['hs2_degradation']['result'],
            'scope':'Completed game utility 1/.5/0 from the original physical seat within BO3. Source BO3 is the cluster. Only a subsequent formal BO3 compares series strength.',
            'candidate_rule':{'maximum_actions':3,'candidates':['frozen DH1-off entire greedy action',
                'frozen original A entire greedy action with its independent factual memory',
                'one legal public tactical alternative from the fixed rule ranking'],
                'exclude':'Forced prompts, setup, permutations of the same unordered multi-pick; report remaining action-order ambiguity and uncovered prompts.'},
            'engineering':{'historical_replay_scan':48,'exact_off_sources':16,'native_probe_max_BO3':16,'roots_per_source_max':2,
                'limit_seconds':3600,'no_scientific_or_training_credit':True,'required_exact_action_and_prompt_rate':1.,
                'required_same_world_same_action_replay_rate':1.,'required_factual_next_transition_agreement':.90,
                'required_factual_terminal_agreement':.80,'minimum_exact_factual_terminal_checks':12,
                'required_slat_coverage':'both physical seats, at least four frozen opponents; exact failures and unsupported terminal recorded separately'},
            'development':{'source_groups':'Existing DH1 may supply debugging, but prospective development/selection labels use fresh complete off series and are excluded from blind validation.',
                'representative':'Uniform hash-selected legal nonforced prompt across the eligible BO3; all source series, losses, wins and no-opportunity sources in the ledger.',
                'enrichment':'One additional root if actions have different public tactical families (attack, target, switching, bench, resource); record pool size and exact inclusion probability.',
                'future_worlds':'Balanced eight opponents and two seats. Public finite-deck mixture with frozen prior, current-hand conditioning uses proper multiset likelihood. Remaining deck and hidden prizes sampled jointly. Factual world is an engine-only sanity check and excluded from scoring labels. Each native world/root RNG is identical across actions, independently verify duplicate branch.',
                'selection_score_streams':'Split hand-bank, selection and independent score RNG by source/round/prompt/purpose. Minimum initial 8 paired worlds per hand per bank with up to 32 only under a predeclared fixed precision cap. Disjoint hand worlds/roots/futures for held-out labels.',
                'four_classes':['original supported among evaluated candidates (sufficient precision)','public alternative with consistent net benefit','reliable hand-conditional practical rank flip','uncertain/uncovered'],
                'minimum_practical_game_utility_gap':.025,'training_candidate_count':1,
                'next_freeze':'After measured engine throughput and development-only opportunity frequency/BO3 variance, mechanically freeze source counts, stop rules and precision before blind opening.'},
            'progression_gates':{'native_comparison':'Stop with measured limitations if repeatability, factual calibration/coverage, or actor visibility fail after bounded project-local repair and live fresh native corroboration.',
                'training':'Only one of a matched-capacity public scorer or a hand-conditioned correction may train if independent development scoring shows practical, repeatable value. Preserve supported original actions and uncertain abstentions.',
                'independent_minimum_actual_switch_gain':.025,'independent_minimum_all_eligible_gain':.0025,
                'independent_require_positive_censoring_inclusive_lower_95':True,
                'hand_requires_positive_increment_vs_matched_public':True,'formal_policy':'Only after net gain, coverage and precision support. Per-arm 5600 planning reference before freezing, baseline DH1-off. If justified separate no-extra, truth and frozen prediction acquisition using same learned endpoint and equal budgets. No outcome-adaptive extension.'},
            'budget':budget,'local_free_bytes':shutil.disk_usage(ROOT).free})
        phase={'status':'native_probe_ready','goal':{'status':'active','created_unix':CREATED,'thread_id':OWNER},'runs':[],
               'protocol':ref(protocol),'source_inventory':ref(inventory),'baseline_budget_used':baseline}
        state['forward_phases']['DH2']=phase
        state.update(current_phase='DH2_NATIVE_PROBE_READY',next_action='Audit complete original DH1 decisions and verify native factual/paired branch reproducibility')
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(inventory.stat().st_size+protocol.stat().st_size)/2**30
        save(state)
        latest=read_json(AUTONOMY/'latest-continuation.json');latest['DH2']=phase;atomic_json(AUTONOMY/'latest-continuation.json',latest)
        print(json.dumps({'protocol':phase['protocol'],'inventory':phase['source_inventory'],'sources':dict(totals)}),flush=True)


if __name__=='__main__':
    register()
