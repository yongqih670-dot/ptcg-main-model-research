"""Freeze exact-panel response calibration after the closed DH2 experiment."""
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

STUDY=AUTONOMY/'activations/DH3-panel-response-calibration-20261202'


def publish(state,phase,status,action):
    phase['status']=status
    state.update(current_phase='DH3_'+status.upper(),next_action=action)
    save(state)
    latest=read_json(AUTONOMY/'latest-continuation.json');latest['DH3']=phase;atomic_json(AUTONOMY/'latest-continuation.json',latest)


def register():
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state); stages=state['forward_phases']; dh1=stages['DH1']; dh2=stages['DH2']
        if dh2['status']!='closed_no_validated_candidate' or dh2['goal']['status']!='complete' or 'DH3' in stages:
            raise ValueError('Expected the archived DH2 closure and one sole controller')
        previous=read_json(verify(dh2['closure'])); review=read_json(verify(dh2['development_review'])); protocol=read_json(verify(dh2['protocol']))
        verify(dh2['goal_completion_receipt']); verify(dh1['endpoint']); verify(dh1['protocol']); verify(protocol['native_paired_engine'])
        development=review['development_sources']; results=[read_json(verify(r)) for r in development]
        journals=[r['journal'] for r in results]; sources=[json.loads(line) for j in journals for line in verify(j).read_text(encoding='utf-8').splitlines()]
        if len(sources)!=16 or len({row['source_trace_sha256'] for row in sources})!=16:
            raise ValueError('The original complete development BO3 denominator changed')
        frozen=read_json(verify(dh1['formal_binding'])); verify(frozen['engine']); opponent_refs=[]
        for name,opponent in frozen['opponents'].items():
            files=[{'path':opponent['path']+'/'+relative,'sha256':digest} for relative,digest in opponent['files'].items()]
            for item in files:verify(item)
            opponent_refs.append({'name':name,'policy':opponent,'files':files})
        for item in frozen['runtime']:
            verify(item)
        roots=[]
        for row in sources:
            verify(row['source']); targets=[]
            for root in row['roots']:
                c=root.get('calibration',{}); fact=root.get('factual_next_opp_prize')
                scored=fact in (0,1) and set(c)=={'old','learned'}
                targets.append({'step':root['root_step'],'round':root['round'],'sample':root['sample'],'pool':root['pool'],
                    'candidate_actions':root['actions'],'status':root['status'],'factual':fact,'old':c.get('old'),'learned':c.get('learned'),
                    'calibratable':scored,'double_zero_miss':scored and fact==1 and all(c[k]['risk']==0. for k in c)})
            roots.append({**{k:row[k] for k in ('task','source','source_trace_sha256','result','BO3_games')},'roots':targets})
        counts=Counter(root['factual'] if root['calibratable'] else 'unavailable' for row in roots for root in row['roots'])
        misses=[(row['source']['path'],root['step']) for row in roots for root in row['roots'] if root['double_zero_miss']]
        if counts!={0:13,1:16,'unavailable':3} or len(misses)!=7:
            raise ValueError('Historical controls, positives or unavailable roots differ from the sealed ledger')
        original_plan=verify(development[0]).parent/'DEVELOPMENT_PLAN.json'; previous_plan=read_json(original_plan)
        verify(previous_plan['learned_response']); verify(previous_plan['DH1_protocol'])
        baseline=dict(state['budget_used']); budget=authorize(state,4,6*3600)
        STUDY.mkdir(); roster=STUDY/'DEVELOPMENT_ROOT_ROSTER.json'
        anchors=[{'episode':'episode-00000.json.gz','step':257,'expected_exact_opponent':[0,0,1,1,0,1,0,1]},
                 {'episode':'episode-00007.json.gz','step':107,'expected_exact_opponent':[0,1,0,1,0,0,0,0]},
                 {'episode':'episode-00003.json.gz','step':10,'expected_exact_opponent':[0]*8}]
        atomic_json(roster,{'at':utcnow(),'subjects':roots,'counts':dict(counts),'complete_source_BO3':len(roots),
            'double_zero_miss_roots':misses,'side_reproduction_checks_development_only':anchors,'source_journals':journals})
        receipt=STUDY/'CALIBRATION_PREREGISTRATION.json'
        atomic_json(receipt,{'at':utcnow(),'authority_source_thread':'00000000-0000-0000-0000-f0fa2d08f80e',
            'controller_thread':OWNER,'previous_DH2':dh2['closure'],'previous_review':dh2['development_review'],
            'DH1_off':dh1['endpoint'],'DH1_protocol':dh1['protocol'],'official_formal_binding':dh1['formal_binding'],
            'native_windows_official':frozen['engine'],'native_windows_paired':protocol['native_paired_engine'],
            'original_world_and_response_plan':ref(original_plan),'response_model':previous_plan['learned_response'],
            'roster':ref(roster),'opponents':opponent_refs,'configuration':{'version':2,'bo':3,'platform':'win32'},
            'development':{'roots':32,'calibratable':29,'positive':16,'negative':13,'worlds':8,'new_scientific_evaluation':False,
             'world_key':'<source replay SHA-256>:<native step>:factual_hand_calibration/independent-risk; original DH2 conditional prior and order',
             'intervention':'Only the opposing decision policy changes. Root is the recorded DH1-off move and its real public memory has consumed the root. Both old policies and the exact frozen competitor start each branch from the same native world and RNG. All opponent prefix choices are verified on original ordered visible prompts, including deck selection, on the original physical seat and policy seed. Engine-private injected values never enter a strategy input.'},
            'calibration_blind_sampling':{'preopening_design':'Use development source-cluster variability and throughput to freeze total sources, worlds and hard caps. Fixed sixteen opponent–physical-seat strata. Draw one uniform eligible active-turn root per source; log all unsupported roots and their reasons. No outcome-adaptive increase. Independent factual calibration, action development, action blind and formal complete BO3s and their descendants are disjoint.',
             'minimum_sources_floor':128,'maximum_sources_ceiling':768,'target_95_halfwidth':.075,'worlds_per_root':8,
             'native_horizon_1':'End of the first subsequent opposing turn or an earlier terminal.',
             'terminal_audit':'On the first scoring world per supported root, continue all arms with their declared policies through the same root+2 boundary and identical frozen rule thereafter. Use completed-game win/draw/loss in the original learner seat. Verify actual engine terminal mechanics independently through the closed native witness; report cutoffs. This tests long-horizon support and judge disagreement, without assuming treated counterfactual values are correct.'},
            'acceptance':{'tolerance_absolute_probability':.15,'require_conservative_two_sided_95_CI_entirely_within_tolerance':True,
                'require_positive_one_sided_or_two_sided_95_improvement_in_Brier_vs_both_legacy_judges':True,
                'require_observed_point_outcome_separation_positive':True,'minimum_supported_source_fraction':.75,
                'minimum_observed_terminal_fraction':.85,'positive_only_sufficient':False,'invalid_endpoints':'Inconclusive if precision or coverage insufficient. If either empirical bias/precision, Brier comparison, or scoring reliability is unqualified, archive and stop without producing training labels.'},
            'downstream_gate':{'actual_change_gain_ge':.025,'all_options_gain_ge':.0025,'censoring_inclusive_95_lower_gt':0,
              'hand_increment_vs_matched_public_gt':0,'requires_blind_calibration_first':True,'formal_BO3_per_arm_planning_reference':5600},
            'budget_initial':budget,'local_available_bytes':shutil.disk_usage(ROOT).free})
        phase={'status':'development_ready','protocol':ref(receipt),'roster':ref(roster),'runs':[],
               'baseline_budget_used':baseline,'controller_thread_id':OWNER,'active_project_goal_requested':False}
        stages['DH3']=phase
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(receipt.stat().st_size+roster.stat().st_size)/2**30
        publish(state,phase,'development_ready','Recreate all 29 historical risk roots with the exact frozen opposing policy')
        print(json.dumps({'protocol':phase['protocol'],'roster':phase['roster'],'denominators':dict(counts),'double_zero_miss':len(misses)}),flush=True)


if __name__=='__main__':register()
