"""Single-owner PB2-D two-rule BO3 experiment."""
from collections import Counter
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.phantom_active_energy import scan_manual_choices
from scripts.hs2_early_control import AUTONOMY, LOCK, STAGE as OLD_D, book, state_for_study
from scripts.hs2_early_experiment import load, old_exclusions
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import order
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_judge_control import STAGE as OLD_JUDGE
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.hs4_run_local import save
from scripts.ko_guard_worker import roots
from scripts.pb2_d_rule_overlay import ARMS
from scripts.pb2_d_rule_worker import load_gzip

STAGE='PB2_D_TWO_PUBLIC_RULES_BO3'
STUDY=AUTONOMY/'activations/PB2-D-two-public-rules-bo3-20261207'
WORKER='scripts/pb2_d_rule_worker.py'
D_SHA='3b83bc378406a7bcb62be19e04c28e8a5a48905a7a20d8e1109ac637f41bb0e3'
RULES=(AUTONOMY/'activations/DH6-ko-target-guard-20261205',
       AUTONOMY/'activations/DH6-phantom-energy-continuity-20261206')


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    index=AUTONOMY/'latest-continuation.json'
    data=read_json(index); data[STAGE]=phase
    atomic_json(index,data)


def bind(state,phase,key,filename,data,status,message):
    path=STUDY/filename
    if path.exists(): raise ValueError(f'An immutable experiment artifact already exists: {filename}')
    atomic_json(path,{'at':utcnow(),**data}); phase[key]=ref(path)
    book(state,path); publish(state,phase,status,message)
    print(phase[key],flush=True)


def verify_spec(spec):
    for path,digest in spec['files'].items():
        verify({'path':spec['path']+'/'+path,'sha256':digest})


def register(state):
    old=state['forward_phases'][OLD_JUDGE]; previous=state['forward_phases'][OLD_D]
    if old['status']!='archived' or previous['status']!='archived':
        raise ValueError('The historical HS2 studies must be sealed')
    D=load(state['forward_phases']['DH1'],'protocol')['A']
    if D['model_sha256']!=D_SHA or D['path']!='agents/learned/pb2-D-PPO-endpoint':
        raise ValueError('The frozen weights do not identify original PB2-D')
    verify_spec(D)
    ko=read_json(RULES[0]/'PREREGISTRATION.json'); calibration=read_json(verify(ko['calibration']))
    direct=read_json(verify(calibration['DH1_protocol']))
    official=read_json(verify(calibration['official_formal_binding']))
    verify(calibration['native_windows_paired'])
    for f in read_json(verify(calibration['native_windows_official']))['files'].values(): verify(f)
    for spec in official['opponents'].values(): verify_spec(spec)
    cards={c['cardId']:c for c in read_json(verify(direct['card_metadata']))['cards']}
    source=read_lanes(previous['survey'])
    historical=[]
    for r in source:
        seat=r['task']['seat']; episode=load_gzip(verify(r['source']))
        _, k=roots(episode,seat,cards); e=scan_manual_choices(episode,seat)['opportunities']
        if k or e:
            historical.append({'source':{q:r[q] for q in ('task','source','source_trace_sha256','complete_public_trajectory')},
                               'registered_guard_screen_steps':k,'registered_energy_steps':[o['step'] for o in e]})
    energy=[r for r in historical if r['registered_energy_steps']]
    remainder=sorted((r for r in historical if not r['registered_energy_steps']),
                     key=lambda r:order('pb2d-overlay-guard-fixture',r['source']['source_trace_sha256']))
    cases=energy+remainder[:max(0,40-len(energy))]
    if not energy or not remainder: raise ValueError('Old D traces do not contain both public opportunities')
    STUDY.mkdir(exist_ok=True)
    baseline=dict(state['budget_used']); budget=authorize(state,16,12*3600)
    phase={'stage_identity':STAGE,'runs':[],'initial_budget':baseline}
    state['forward_phases'][STAGE]=phase
    runtime=[ref(ROOT/f) for f in (WORKER,'scripts/pb2_d_rule_overlay.py','ptcg_lab/tr17_memory_agent.py',
        'ptcg_lab/damage_counter_ko_guard.py','ptcg_lab/damage_counter_plan.py','ptcg_lab/phantom_active_energy.py',
        'ptcg_lab/evaluate.py','ptcg_lab/own_looking_prior.py','ptcg_lab/hs4_repaired_prior.py',
        'scripts/ko_guard_worker.py','scripts/ko_guard_visible_proof.py','scripts/damage_counter_mechanics.py')]
    bind(state,phase,'fixture_binding','NATIVE_ACCEPTANCE_BINDING.json',{
        'D':D,'paired_mechanics_engine':calibration['native_windows_paired'],
        'official_engine':calibration['native_windows_official'],'official_panel':calibration['official_formal_binding'],
        'public_donor_decks':direct['training_prior'],'public_card_metadata':direct['card_metadata'],
        'old_guard_rule':ref(RULES[0]/'PREREGISTRATION.json'),'visible_guard_seed':ref(RULES[0]/'VISIBLE_SEED_AMENDMENT.json'),
        'old_energy_rule':ref(RULES[1]/'PREREGISTRATION.json'),'old_native_energy':ref(RULES[1]/'NATIVE_ATTACH_FIXTURE.json'),
        'runtime':runtime,'fixture_previous_sealed_survey':previous['survey'],'accepted_old_source_count':len(source),
        'historical_guard_sources':sum(bool(r['registered_guard_screen_steps']) for r in historical),
        'historical_energy_sources':len(energy),'cases':cases,'remaining':remainder[max(0,40-len(energy)):],
        'budget':budget,'scope':'Original PB2-D public prefix. Check every played action, forced count, policy RNG and exact recurrent memory against the naked policy on the same observations. Native guard forks use the cloned D snapshot, both entire allocations, the same registered public legality and visible seed. Old sources are used for technical acceptance only.',
    },'fixture_ready','Check original D policy identity and both native interventions')
    print({'original_D_fixtures':len(cases),'energy_sources':len(energy),'all_eligible_guard_sources':
           sum(bool(r['registered_guard_screen_steps']) for r in historical)},flush=True)
    return phase


def do_job(state,phase,mode,assignments,key,hard_seconds):
    phase['protocol']=phase[key]
    return launch(state,phase,mode,assignments,WORKER,hard_seconds,publisher=publish)


def rows_for(phase,mode):
    return [r for run in phase['runs'] if run['mode']==mode and 'result' in run for r in read_lanes(run['result'])]


def freeze(state,phase):
    all_rows=rows_for(phase,'fixture')+rows_for(phase,'fixture_extra')
    energies=[e for r in all_rows for e in r['native_energy_checks']]
    ko=[k for r in all_rows for k in r['ko_proofs']]
    real=[k for k in ko if k['proof'].get('programs',{}).get('guarded')]
    paid=[r for r in energies if r['covered']]
    if not paid or not real:
        raise ValueError(f'Need positive native support before formal BO3: energy {len(paid)}, guarded KO {len(real)}')
    plan=load(phase,'fixture_binding'); panel=read_json(verify(plan['official_panel']))
    if len(panel['opponents'])!=8: raise ValueError('The original eight-opponent panel differs')
    banned_public,banned_actor=map(set,old_exclusions(state))
    for key in (OLD_D,OLD_JUDGE):
        for r in read_lanes(state['forward_phases'][key]['survey']):
            banned_public.add(r['complete_public_trajectory']); banned_actor.add(r['source_trace_sha256'])
    rng=random.Random(202612074250)
    scenarios=[(o,s) for o in sorted(panel['opponents']) for s in (0,1)]
    schedule=[]
    for block in range(8):
        order_rows=[(i,o,s,r) for i,(o,s) in enumerate(scenarios) for r in (2*block,2*block+1)]
        rng.shuffle(order_rows)
        for i,o,s,r in order_rows:
            arms=list(ARMS); rng.shuffle(arms)
            for arm in arms:
                seq=len(schedule)
                schedule.append({'id':1060000+seq,'block':block,'opponent':o,'seat':s,'arm':arm,
                                 'replicate':r,'policy_seed':202612074300+2*(r*16+i)})
    cells=Counter((r['arm'],r['opponent'],r['seat']) for r in schedule)
    if len(schedule)!=1024 or len(cells)!=64 or set(cells.values())!={16}:
        raise ValueError('The registered 4 × 256 fixed schedule is not balanced')
    acceptance={'full_original_d_fixtures':len(all_rows),'exact_action_and_gru_prompts':sum(r['complete_actor_prompts_exact'] for r in all_rows),
                'guard_native_eligible':len(ko),'guard_mechanics_covered':sum(k['proof']['status']=='covered' for k in ko),
                'guard_positive_full_allocation':len(real),'native_basic_attachment_fixtures':len(energies),
                'native_payment_verified':len(paid),'native_payments_legal_phantom':sum(all(w['attach']['post_attach_phantom_legal']
                    for w in r['worlds']) for r in paid)}
    print(acceptance,flush=True)
    inherited={k:v for k,v in plan.items() if k not in ('at','cases','remaining','budget')}
    bind(state,phase,'formal_binding','PREREGISTRATION.json',{
        **inherited,'fixture_runs':[r for r in phase['runs'] if r['mode'].startswith('fixture')],
        'native_acceptance':acceptance,'arms':ARMS,'schedule':schedule,'excluded_visible_trajectories':sorted(banned_public),
        'excluded_actor_observation_traces':sorted(banned_actor),
        'think_budget':'Official unchanged Windows CABT v2 BO3 time budget. Each arm shadows the same public proof for logging; only assigned interventions can replace D. One CPU Torch thread per evaluation worker. Native proof is two finite local reconstructions of the same complete effect, no future policy lookahead to decide a winner.',
        'seeds':'Common frozen policy seed per opponent/physical-seat/slot across all four arms. Official native RNG is unexposed. Native series are independent sources and no paired inferential comparison is used.',
        'technical_failures':'At most one same-slot retry for a technical environment failure with no illegal action, policy randomized fallback or timeout. Keep every actual attempt. A policy-invalid, timeout, unexpected policy random fallback or exhausted slot keeps its failed denominator and invalidates any claim of four complete rows. No replacement or extra samples based on outcomes.',
        'endpoints':'Main BOTH minus D strict BO3 win rate, equal weights across eight opponents and physical seats. Auxiliary KO minus D and ENERGY minus D. Wins, draws and losses all retained. Draws are nonwins for the primary; half-point score is descriptive. Interaction BOTH−KO−ENERGY+D is descriptive.',
        'statistics':'20,000 independent whole-BO3 bootstrap resamples separately within arm×opponent×seat. Practical five percentage points is descriptive. A confidence interval entirely below −5 indicates evidence of a large regression. Intervals crossing zero leave a direction uncertain even when a point estimate is positive. No promotion, training or sample extension.',
        'fixed_full_bo3_per_arm':256,'fixed_per_arm_cell':16,'one_controlled_job_at_a_time':True,
    },'formal_ready','Run the locked complete BO3 schedule without performance-based changes')


def control(segment):
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases'].get(STAGE) or register(state)
        if phase['status'] in ('fixture_ready','fixture_failed'):
            do_job(state,phase,'fixture',load(phase,'fixture_binding')['cases'],'fixture_binding',7200)
        if phase['status'] in ('fixture_complete','fixture_extra_failed'):
            old=rows_for(phase,'fixture')
            if not any(e['proof'].get('programs',{}).get('guarded') for r in old for e in r['ko_proofs']):
                extra=load(phase,'fixture_binding')['remaining']
                if extra: do_job(state,phase,'fixture_extra',extra,'fixture_binding',7200)
        if segment=='fixture': return
        if phase['status'] in ('fixture_complete','fixture_extra_complete'):
            freeze(state,phase)
        plan=load(phase,'formal_binding')
        if phase['status'] in ('formal_ready','formal_complete','formal_failed'):
            old=rows_for(phase,'formal')
            assigned={r['task']['id'] for r in old}
            if len(assigned)!=len(old): raise ValueError('The retained formal receipts contain duplicates')
            for wave in range(8):
                chunk=[r for r in plan['schedule'] if r['block']==wave and r['id'] not in assigned]
                if chunk: do_job(state,phase,'formal',chunk,'formal_binding',7200)
        if phase['status']=='formal_complete':
            from scripts.pb2_d_rule_report import archive
            archive(state,phase)


if __name__=='__main__':
    control(sys.argv[1] if len(sys.argv)>1 else 'all')
