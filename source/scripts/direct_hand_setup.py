"""Freeze the common direct-action hand experiment and both BO3 schedules."""
import math
from pathlib import Path
import random
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK, idle

STUDY = AUTONOMY/'activations/DH1-direct-hand-20261129'
GOAL_CREATED = 1795885695
GIB = 2**30
MODES = ('off', 'prediction', 'truth')


def train_slots(opponents):
    """Per cell, assign balanced blocks of two truth, one predicted and one off."""
    total = sum(o['weight'] for o in opponents)
    exact = [384 * o['weight'] / total for o in opponents]
    sizes = [int(x) for x in exact]
    for index in sorted(range(len(sizes)), key=lambda i:(sizes[i]-exact[i], opponents[i]['id']))[:384-sum(sizes)]:
        sizes[index] += 1
    stream = random.Random(2026112901)
    blocks = [(seat, index) for seat in (0,1) for index, count in enumerate(sizes) for _ in range(count)]
    stream.shuffle(blocks)
    tasks = []
    for seat, index in blocks:
        modes = ['truth', 'truth', 'prediction', 'off']
        stream.shuffle(modes)
        for mode in modes:
            slot = len(tasks)
            tasks.append({'series_id':slot,'seat':seat,'opponent':opponents[index]['id'],
                          'mode':mode,'truth_channel_masked':mode!='truth','policy_seed':202611293000+slot*2})
    return tasks


def eval_slots(opponents):
    rng = random.Random(2026112902)
    blocks = [(index, seat, replicate) for index in range(len(opponents)) for seat in (0,1) for replicate in range(350)]
    rng.shuffle(blocks)
    tasks = []
    for matching_slot,(index,seat,replicate) in enumerate(blocks):
        modes = list(MODES)
        rng.shuffle(modes)
        for mode in modes:
            tasks.append({'schedule_slot':len(tasks),'matched_slot':matching_slot,'opponent':opponents[index]['opponent_id'],
                'replicate':replicate,'seat':seat,'mode':mode,'policy_seed':202611294000+matching_slot*2})
    return tasks


def register():
    began = time.monotonic()
    with exclusive(LOCK):
        s = read_json(AUTONOMY/'state.json'); idle(s)
        hs = s['forward_phases']['HS4']; old = s['forward_phases']['PF1']
        if 'DH1' in s['forward_phases'] or hs['hs2_degradation']['goal']['status']!='complete':
            raise ValueError('Expect a single new direct-action study after closure')
        previous = read_json(verify(old['protocol']))
        roster = read_json(verify(hs['open_hand_bo3']['inputs']))
        assert previous['D_model']['sha256']==roster['base']['model_sha256']
        assert previous['predictor']==roster['predictor']
        panel_ref = previous['training']['frozen_opponents']
        panel = read_json(verify(panel_ref))['opponents']
        for key in ('D_model','predictor','training_prior','predictor_card_protocol'):
            verify(previous[key])
        projection = read_json(verify(old['feature_schema']))['fixed_projections']; verify(projection)
        for spec in (roster['base'], *(r['policy'] for r in roster['opponents']), *panel):
            for name,digest in spec['files'].items():
                verify({'path':f'{spec["path"]}/{name}','sha256':digest})
        STUDY.mkdir()
        auth = STUDY/'AUTHORITY.json'
        atomic_json(auth, {'at':utcnow(),'thread':OWNER,'source_thread':'00000000-0000-0000-0000-f0fa2d08f80e',
            'goal_created':GOAL_CREATED,'scope':'3,072 fresh on-policy BO3 for one direct-action model and 5,600 full BO3 per input mode. Prospective execution and storage cap amendments by measured need are authorized.',
            'restricted_truth':'Authorized current hand in private research engine process for truth mode only. No online/in-competition access, hidden future, hidden prizes or unauthorized export.'})
        train = STUDY/'TRAIN_SCHEDULE.json'
        evaluation = STUDY/'FORMAL_SLOTS.json'
        workloads = train_slots(panel); formal = eval_slots(roster['opponents'])
        assert len(workloads)==3072 and len(formal)==16800
        atomic_json(train,{'at':utcnow(),'tasks':workloads,'original_PF1_opponents':panel_ref,
            'seed':2026112901,'fixed_mode_totals':{'truth':1536,'prediction':768,'off':768}})
        atomic_json(evaluation, {'at':utcnow(),'tasks':formal,'seed':2026112902,'per_opponent_seat_mode':350,
            'frozen_panel':roster['opponents'],'mode_counts':dict.fromkeys(MODES,5600),'official_environment_seed_exposed':False})
        cap_file = AUTONOMY/'policy.json'; policy = read_json(cap_file); cap = policy['budget']; before = dict(cap)
        baseline = dict(s['budget_used']); free=shutil.disk_usage(ROOT).free
        estimates={'GPU_job_hours':58,'CPU_job_hours':48,'raws':64,'working_initial_local_growth_GiB':4}
        if free/GIB<cap['disk_free_gib_min']+estimates['working_initial_local_growth_GiB']:
            raise OSError('Cannot stage the bounded local fixture with physical reserve')
        cap['gpu_job_wall_hours_max']=max(cap['gpu_job_wall_hours_max'],math.ceil(baseline['gpu_job_wall_hours']+58+cap['gpu_job_wall_hours_reserved_final']))
        cap['cpu_job_wall_hours_max']=max(cap['cpu_job_wall_hours_max'],math.ceil(baseline['cpu_job_wall_hours']+48+cap['cpu_job_wall_hours_reserved_final']))
        cap['executed_research_experiments_max']=max(cap['executed_research_experiments_max'],baseline['executed_research_experiments']+64+policy['stopping']['new_raw_research_runs_reserved_final'])
        atomic_json(cap_file,policy)
        budget = STUDY/'INITIAL_BUDGET.json'
        atomic_json(budget,{'at':utcnow(),'authority':ref(auth),'baseline':baseline,'before':before,'after':cap,'initial_estimate':estimates,
            'banked_final_reserves':{'GPU_hours':cap['gpu_job_wall_hours_reserved_final'],'CPU_hours':cap['cpu_job_wall_hours_reserved_final'],
                'raws':policy['stopping']['new_raw_research_runs_reserved_final'],'physical_free_GiB':cap['disk_free_gib_min']},
            'physical_local_bytes':free,'server_requires_fresh_owned_root_probe':True,'server_HDD4_owned_root':ACTIVE,'project_id':PROJECT})
        protocol = STUDY/'PREREGISTRATION.json'
        atomic_json(protocol,{'at':utcnow(),'authority':ref(auth),'D_bundle':previous['D_bundle'],'D_model':previous['D_model'],
            'A':roster['base'],'predictor':previous['predictor'],'training_prior':previous['training_prior'],
            'predictor_card_protocol':previous['predictor_card_protocol'],'fixed_projections':projection,
            'original_PF1_protocol':old['protocol'],'engine_manifest':old['engine_manifest_binding'],
            'previous_open_hand_baseline':hs['open_hand_bo3']['result'],'budget':ref(budget),
            'training_schedule':ref(train),'formal_schedule':ref(evaluation),'card_metadata':roster['card_metadata'],
            'input_rule':'The three modes share one count vector, including a reserved unknown-card bucket, and the public hand size. Two flags distinguish information disabled from source unavailable, and empty known hand stays available. Truth input keeps repeats. Predicted counts are HS2 posterior-weighted empirical expectations with 32 sampled candidate hands and the frozen prior, using public evidence. No explicit truth/prediction mode flag enters the network. Critic uses only the public frozen A state projection.',
            'training_rule':'One shared residual/value end point, frozen A/HS2 and zero output initialization. Truth is revealed on exactly half of complete BO3 (stratified p=.5); the other half of the full series are split equally between prediction and off, with no additional within-series masking. A complete BO3 stays in one mode. PF1 PPO parameters and game reward are reused. Optimize final complete input batch before sealing. No efficacy gate before requested formal comparison.',
            'formal_rule':'Each of eight frozen opponents × two physical seats × three modes plays 350 complete BO3. All arms use the identical endpoint including disabled arm. All seed/slot assignments here are fixed; the endpoint and engine/public behavior hashes are bound in a separate receipt before formal play. Do not monitor outcomes for resizing or picking. Keep failures and retries; exact once by slot. Historical/engineering/training games excluded.',
            'analysis':{'primary':'truth minus off, strict BO3 win rate','secondary':['prediction minus off','truth minus prediction'],
                         'strata_equal_weight':True,'bootstrap_replicates':20000,'bootstrap_seed':2026112903,
                         'simultaneous_familywise_error':.05,'draw':.5},
            'technical_contract':{'no_search':True,'protected_shared_resources':True,'max_one_heavy_job':True,
                'fixed_training_target_BO3':3072,'unique_endpoint':True,'two_acknowledged_cold_points':True,
                'always_hide_true_future_cards':True,'wires_require_real_native_fixture':True,'official_pre_match_end_point_binding_required':True}})
        s['forward_phases']['DH1']={'status':'fixture_preparation','controller_thread_id':OWNER,'authority':ref(auth),
            'protocol':ref(protocol),'goal':{'status':'active','created_unix':GOAL_CREATED,'thread_id':OWNER},
            'budget':ref(budget),'baseline_budget_used':baseline,'runs':[],'training_cursor':0,'formal_complete_BO3':dict.fromkeys(MODES,0)}
        s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        s['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in STUDY.iterdir())/GIB
        s.update(current_phase='DH1_FIXTURE_PREPARATION',next_action='Verify real engine hand isolation and zero-head parity before recoverable PPO')
        save(s)
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as stream:
            stream.write('\n\n### 2026-11-29 直接出招的手牌信息对照\n\n共享残差策略训练 3,072 场，正式三组每组 5,600 场。见 [预注册](activations/DH1-direct-hand-20261129/PREREGISTRATION.json)。\n')
        print({'protocol':ref(protocol),'train':ref(train),'formal':ref(evaluation),'status':'fixture_preparation'},flush=True)


if __name__=='__main__':
    register()
