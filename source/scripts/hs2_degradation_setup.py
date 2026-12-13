"""Freeze the crossed HS2 search degradation diagnosis before scoring."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_perspective_setup import STUDY as PERSPECTIVE
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK, idle

STUDY = PERSPECTIVE.parent/'continuation-value-20261128'
GOAL_CREATED = 1795879278


def runtime():
    files=('scripts/hs2_degradation_setup.py','scripts/hs2_degradation_control.py',
           'scripts/hs2_degradation_worker.py','scripts/hs2_perspective_audit.py',
           'ptcg_lab/hs4_response_policy.py')
    return [ref(ROOT/f) for f in files]


def register():
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state)
        h=state['forward_phases']['HS4']; old=h['hs2_perspective']
        if 'hs2_degradation' in h or old['goal']['status']!='complete':
            raise ValueError('Expected a single new diagnostic after perspective closure')
        p=read_json(verify(old['protocol'])); nn=read_json(verify(h['attackcontinuity']['protocol']))
        roster=read_json(verify(nn['source_roster'])); original=next(r for r in old['runs'] if r['mode']=='independent' and r.get('metrics'))
        windows=roster['windows_native']; verify(windows); verify(nn['response_model'])
        verify(old['closure']); verify(p['original_S2_sources']); verify(original['new_sources'])
        for source in p['original_files']:
            verify(source['copy'])
        if old.get('support_runtime'):
            verify(old['support_runtime'])
        budget=authorize(state,2,2*7000)
        STUDY.mkdir()
        protocol=STUDY/'DIAGNOSIS_PREREGISTRATION.json'
        atomic_json(protocol,{'at':utcnow(),'goal_created':GOAL_CREATED,'controller':OWNER,
          'previous_closure':old['closure'],'original_perspective_inputs':old['protocol'],
          'original_support_bytes':old.get('support_runtime'),'original_search_schedule':p['original_search_schedule'],
          'historical_S2_sources':p['original_S2_sources'],'historical_A_sources':original['new_sources'],
          'historical_S2_audit':old['old_audit'],'historical_A_audit':old['independent_audit'],
          'paired_engine':windows,'response_model':nn['response_model'],'card_metadata':nn['card_metadata'],
          'runtime':runtime(),'budget':budget,'limit_seconds_per_cohort':7000,
          'cohorts':{'S2':64,'A':64,'root_limit_per_BO3':1,'seed':'HS2-CV-20261128-fixed-root'},
          'root_selection':'Historical S2 uses first recorded A-vs-S2 divergence, before any divergence within the full series. A uses the minimum SHA256 priority among supported eligible prompts at turn >=1. Rebuild exact A memory; reject an archived S2 candidate outside the frozen list. Retain every source without an eligible or reconstructible root. Cohorts are development only.',
          'variables':{'rollout':['legacy heuristic both sides','exact A at own decisions and fixed HS4 learned public response at opposing decisions'],
                       'leaf':['original HS2 WDL','game-terminal continuation from the identical leaf on a new RNG suffix (diagnostic reference only)']},
          'controlled':['original candidates 4, cap 24 continuation actions or start of turn+2, same 8-world original prior, same learned HS2 posterior weights from original root, same order/tie break','every independent scoring bank uses common worlds and paired native draws across all candidates, original observations and both learned/heuristic opponent judges'],
          'rng':{'selection':202611288401,'leaf_suffix':202611288402,'terminal_old':202611288403,'terminal_trained':202611288404},
          'terminal':{'worlds_per_judge':4,'step_limit':1200,'turn_limit':32,'A_through_one_following_own_turn':True},
          'gates':{'minimum_native_root_coverage':.80,'minimum_independent_terminal_coverage':.80,'minimum_gain_over_old':.025,
             'positive_conservative_95_lower':True,'positive_gain_both_terminal_judges':True,
             'selection_tail_complete_fraction':.80,'minimum_A_difference_point':0.,'minimum_changed_root_count':24,
             'dominance_minimum_gap_between_single_replacements':.015,
             'candidate_gate':'Only one component retires the old choice. A branch scored with terminal continuation is an offline reference and cannot itself deploy; if leaf dominates, fit and freeze a small public-only leaf correction on development labels before new validation. If direction, support, or separation fails, close as mixed or insufficient. Formal BO3 requires a separately frozen independent validation and no direct reuse of terminal score worlds.'},
          'statistics':{'bootstrap_seed':202611288405,'bootstrap_replicates':20000,'unit':'complete source BO3 in cohort, physical seat and opponent; terminal scores are simulated single-game outcomes. Unfinished paired outcomes bounded in [0,1].'},
          'platform':'Exact archived S2 Python scorer, candidate generator, predictor and A weights. Deterministic Windows paired native adapter; archived Linux native RNG unavailable. Do not claim a recreation of each archived action.'})
        h['hs2_degradation']={'status':'diagnosis_ready','goal':{'status':'active','created_unix':GOAL_CREATED,'thread_id':OWNER},
            'protocol':ref(protocol),'runs':[],'baseline_budget':dict(state['budget_used'])}
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=protocol.stat().st_size/2**30
        state.update(current_phase='HS2_DEGRADATION_DIAGNOSIS_READY',next_action='Run both paired diagnostic cohorts in sequence')
        save(state)
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as stream:
            stream.write('\n\n### HS2 改招后的续走和叶子估值\n\n锁定历史 S2 首次分歧、原版 A 局面和四组交叉诊断。见 [预注册](activations/HS2-scale-prediction-20261116/continuation-value-20261128/DIAGNOSIS_PREREGISTRATION.json)。\n')
        print(json.dumps({'protocol':ref(protocol),'historical_S2_BO3':64,'historical_A_BO3':64}),flush=True)


if __name__=='__main__':
    register()
