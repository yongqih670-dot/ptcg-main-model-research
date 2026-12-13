"""Freeze the NV02 protocol after engineering prep passes.

Writes PROTOCOL.json (no self-hash) plus an EXTERNAL receipt
PROTOCOL_RECEIPT.json binding sha256(PROTOCOL.json) and the protocol's input
hashes, per the NV02 naming/retention rules. Refuses to freeze unless the
engineering-prep gates are present and passing.
"""
import json,sys,time,hashlib
from pathlib import Path
NV02=Path(__file__).resolve().parent
PROJECT=NV02.parents[1]
NV01=NV02.parent/'nv01_m1_overnight_20261031'
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()

def main():
    old=NV02/'PROTOCOL.json'
    if old.exists():
        (NV02/'PROTOCOL.v1.json').write_text(old.read_text(encoding='utf-8-sig'),encoding='utf-8')
    gates={}
    arm=json.loads((NV02/'ARM_INITIAL_CHECK.json').read_text(encoding='utf-8-sig'))
    gates['arm_initial_check']=arm.get('ALL_OK') is True
    stats=json.loads((NV02/'NV02_STATS_REGRESSION.json').read_text(encoding='utf-8-sig')) if (NV02/'NV02_STATS_REGRESSION.json').exists() else None
    gates['stats_regression']=bool(stats and stats.get('ALL_OK'))
    gates['stats_scipy_library']=bool(stats and stats.get('t_critical_all_match') and stats.get('power_crosscheck_ok'))
    rounds=json.loads((NV02/'REPLAY_ACCEPTANCE_ROUNDS.json').read_text(encoding='utf-8-sig'))
    gates['replay_rounds_tabulated']=rounds['rounds']['round1_revision_20261031']['runs']==12 and rounds['rounds']['round2_revision2_20261031']['runs']==12
    r1=rounds['rounds']['round1_revision_20261031'];r2=rounds['rounds']['round2_revision2_20261031']
    # computed, not hardcoded: the recorded split must match the per-run details
    gates['replay_round1_split_consistent']=(r1['strict_envelope_pass']==sum(1 for x in r1['run_details'] if x.get('strict_pass'))
        and r1['within_4x_pass']==sum(1 for x in r1['run_details'] if x.get('within_4x') and all(x['within_4x'].values())))
    gates['replay_round2_split_consistent']=(r2.get('strict_envelope_pass')==sum(1 for x in r2['run_details'] if x.get('strict_pass') and all(x['strict_pass'].values()))
        and r2.get('within_4x_pass')==sum(1 for x in r2['run_details'] if x.get('within_4x') and all(x['within_4x'].values())))
    gates['replay_explicit_non_passing']=bool(rounds['explicit_non_passing_items']['round1_strict']) and bool(rounds['explicit_non_passing_items'].get('round2_strict'))
    gates['replay_no_false_full_pass']=gates['replay_round1_split_consistent'] and gates['replay_round2_split_consistent'] and gates['replay_explicit_non_passing']
    power_p=NV02/'POWER_V3.json'
    gates['power_sim_completed']=power_p.exists()
    pv=json.loads((NV02/'PROTOCOL_VALIDATION_SELFTEST.json').read_text(encoding='utf-8-sig')) if (NV02/'PROTOCOL_VALIDATION_SELFTEST.json').exists() else {}
    gates['protocol_validation_selftest']=pv.get('ALL_OK') is True
    ac=json.loads((NV02/'ARM_CHECK_V2.json').read_text(encoding='utf-8-sig')) if (NV02/'ARM_CHECK_V2.json').exists() else {}
    gates['arm_check_v2']=ac.get('ALL_OK') is True
    if not all(gates.values()):
        print(json.dumps({'frozen':False,'gates':gates}),flush=True)
        raise SystemExit('engineering prep gates not all passed; stay in preparation stage')
    power=json.loads(power_p.read_text(encoding='utf-8-sig'))
    import datetime
    seeds=[2026110101+i for i in range(6)]
    protocol={'scope_id':'NV02-lr-threearm-20261031','frozen_at':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
      'question':'Under the same training dose, does raising the residual-branch learning rate make the added features produce a clearer policy effect and stable gains?',
      'positioning':'exploratory (declared before the experiment; analysis rules fully preregistered)',
      'arms':{'B0':'residual branch disabled','M1-original':'original residual head, lr 1e-5','M1-LR':'residual param group lr 1e-3, everything else identical to M1-original'},
      'candidate_note':'1e-3 is a preregistered larger-step intervention to raise the chance of observing branch response; not claimed optimal; 10x is NOT claimed ineffective; no multi-lr winner picking',
      'parent':{'path':str(NV01/'checkpoints'/'TR11_parent.pt'),'sha256':sha(NV01/'checkpoints'/'TR11_parent.pt'),'unique_decisions':49173,'version':8},
      'seeds':seeds,'arm_order':{'rule':'each arm appears once at each training position per two seed blocks',
        'order':['s1:[B0,M1o,M1-LR]','s2:[M1-LR,M1o,B0]','s3:[M1o,M1-LR,B0]','s4:[B0,M1-LR,M1o]','s5:[M1-LR,B0,M1o]','s6:[M1o,B0,M1-LR]']},
      'training':{'per_model_new_unique':32768,'total_target':589824,'dose_accounting':'real unique first-epoch successfully optimized coverage; complete-BO3 overrun reported per arm',
        'PPO':{'gamma':1.0,'lambda':1.0,'actor_lr':1e-05,'value_lr':0.0001,'residual_lr':{'M1-original':1e-05,'M1-LR':1e-03,'B0':'n/a'},
               'clip':0.2,'epochs':2,'entropy':0.01,'value_coef':0.5,'max_grad_norm':0.5,'target_kl':0.02,'rollout':2048,'minibatch':256},
        'precision':'CUDA, TF32 off, torch 2.11.0+cu128','training_opponent':'public ppo (fixed), seeds 230101+series_id, seats alternate series_id%2'},
      'evaluation':{'per_model_BO3':300,'opponents':{'lucario':100,'alakazam':100,'archaludon':100},'seats 50/50':'per opponent',
        'total_BO3':5400,'eval_seed_formula':'2026120100 + seed_index*100000 + opponent_index*1000 + sample_index',
        'fixed_endpoints_only':True,'no_checkpoint_shopping':True,'no_sample_extension':True},
      'statistics':{'module':'nv02_stats.py (same function for power simulation and formal analysis)','module_sha256':sha(NV02/'nv02_stats.py'),
        'score':'win 1 / draw 0.5 / loss 0','bootstrap':{'resamples':20000,'strata':'seed x opponent x seat, both arms resampled independently within stratum','seed':20261101},
        't_interval':'six seed diffs, df=5','pass_rule':'both CI lower bounds > 0 AND >= 5/6 seeds positive AND reliability acceptance',
        'fixed_sequence':['H1: M1-LR > B0','H2: M1-LR > M1-original (only if H1 passed)'],
        'non_passing_comparisons':'descriptive only'},
      'power':power,
      'mechanism_monitoring':{'corpus':'frozen before training (same as revision2 corpus rule; dev material, not an independent generalization set)',
        'metrics':'KL(on/off), TV, max action-prob delta, argmax flip rate (gated states reported separately); per-layer realized update RMS, post-clip gradients, KL skip rate, effective coverage',
        'interpretation_limits':'zero argmax flips on the corpus only means no observed greedy change there; mechanism metrics never substitute for win-rate evidence or prove feature-semantics value'},
      'restore_and_tolerance':{'full_pre_post_state_retained_for_restore_checks':True,
        'numeric_tolerances':{'restore_fixture':{'logp_abs':1e-4,'value_abs':2e-4},'frozen_from':'independent engineering baselines: LM02 correctness tolerances + revision2 replay repeatability envelopes (~1.2e-7 abs) + per-tensor ULP reporting',
        'no_post_hoc_relaxation':True}},
      'budget':{'training_wall_hours_estimate':[6.2,6.5],'wall_window_planning_hours':10,'gpu_job_hours_estimate':6.3,'cpu_eval_job_hours_estimate':8.4,
        'note':'estimates only; actual tickets are the budget record','diagnostic_costs':'separately itemized, never merged into scientific volume'},
      'stop_rules':['non-finite values','two consecutive sampled batches with zero successful first-epoch coverage','hardware hard protection trigger',
        'positive updates resume only from complete latest state; never restart from parent'],
      'boundaries':{'mainline_independent':True,'tr14_untouched':True,'no_champion_update':True,'no_submission':True,
        'dev_panel_limitation':'three development opponents cannot substitute for the mainline full promotion gate'},
      'inputs_sha256':{'nv02_stats':sha(NV02/'nv02_stats.py'),'protocol_validation':sha(NV02/'protocol_validation.py'),
        'arm_check_v2':sha(NV02/'arm_check_v2.py'),'corpus_builder':sha(NV02/'nv02_corpus.py'),
        'corpus_rule_sha256':__import__('hashlib').sha256(__import__('json').dumps(__import__('nv02_corpus').RULE,sort_keys=True).encode()).hexdigest(),
        'arm_initial_check_result':sha(NV02/'ARM_INITIAL_CHECK.json'),'arm_check_v2_result':sha(NV02/'ARM_CHECK_V2.json'),
        'protocol_validation_selftest':sha(NV02/'PROTOCOL_VALIDATION_SELFTEST.json'),
        'replay_acceptance_rounds':sha(NV02/'REPLAY_ACCEPTANCE_ROUNDS.json'),'power_v3':sha(power_p),
        'parent_checkpoint':sha(NV01/'checkpoints'/'TR11_parent.pt'),
        'opponents':sha(NV01/'configs'/'opponents.json'),
        'acceptance_rules':{'stats_regression':sha(NV02/'NV02_STATS_REGRESSION.json'),
            'note':'all acceptance-rule documents are hash-bound here; old protocol (PROTOCOL.v1.json) and all prior reports preserved unchanged'},
        'source_manifest_note':'NV01 frozen source (95 files) reused; runtime diffs accepted in revision records'},
      'execution_boundaries':{'mainline_TR15_priority':'mainline TR15 has priority; NV02 heavy compute must queue behind any mainline recompute task',
        'queue_rule':'one heavy compute task at a time; NV02 training never runs concurrently with mainline recompute',
        'no_auto_start':'this freeze authorizes nothing; formal training requires a separate explicit launch authorization',
        'accounting':'all prior results and costs preserved; failed computations separately itemized; positive updates resume only from complete state',
        'tr15_isolation':'no TR15 endpoints, states or artifacts are used anywhere in NV02'},'receiver_note':'diagnostic costs itemized separately; replay GPU compute recorded as diagnostic GPU usage',
      'launch':'requires explicit user go after this freeze; this freeze itself starts nothing'}
    p=NV02/'PROTOCOL.json'
    p.write_text(json.dumps(protocol,indent=1,ensure_ascii=False),encoding='utf-8')
    receipt={'protocol_sha256':sha(p),'bytes':p.stat().st_size,'frozen_at':protocol['frozen_at'],
        'input_hashes_in_receipt':{'power_v3':protocol['inputs_sha256']['power_v3'],'arm_check':protocol['inputs_sha256']['arm_initial_check_result'],
            'stats_module':protocol['inputs_sha256']['nv02_stats']}}
    (NV02/'PROTOCOL_RECEIPT.json').write_text(json.dumps(receipt,indent=1,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'frozen':True,'protocol_sha256':receipt['protocol_sha256'],'receipt':'PROTOCOL_RECEIPT.json (external binding; manifest excludes its own hash)'},ensure_ascii=False))

if __name__=='__main__':main()
