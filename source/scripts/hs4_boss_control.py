"""Freeze and admit the timed independent-development Boss pairing."""
import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_boss_inventory import BOSS_DIR
from scripts.hs4_register import AUTONOMY,priority,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,dispatch,idle

WORKER='scripts/hs4_boss_worker.py'
RUNTIME=(WORKER,'scripts/hs4_boss_report.py','scripts/hs4_boss_inventory.py','scripts/hs4_pressure_probe.py',
         'ptcg_lab/hs4_boss.py','ptcg_lab/hs4_repaired_prior.py','ptcg_lab/hs2_predictor.py','ptcg_lab/hs3_hand_reset.py',
         'ptcg_lab/opponent_hand_search.py','ptcg_lab/tr17_memory_agent.py','ptcg_lab/hs4_response_policy.py')


def register():
    began=time.monotonic()
    with exclusive(LOCK):
        state,policy=(read_json(AUTONOMY/f'{name}.json') for name in ('state','policy')); idle(state)
        h=state['forward_phases']['HS4']; phase=h['boss']
        if phase['status']!='inventory_archived':
            raise ValueError('Expected sealed actual turn inventory before registering native pairing')
        original=read_json(verify(phase['protocol'])); result=read_json(verify(phase['inventory']))
        cohort=read_json(verify(original['development_sources'])); previous=read_json(verify(h['combo']['protocol']))
        for binding in original['runtime']:
            verify(binding)
        if result['BO3']!=192 or result['counterfactual_comparisons'] or result['fresh_holdout_opened']:
            raise ValueError('Development source was not factual inventory only')
        settings={'worlds':6,'ess_floor':3.5,'ess_minimum':3.,'edge':.025,'root_seed':2026112382,'world_seed':2026112383,
                  'max_roots_per_BO3':2,'short_step_limit':128,'terminal_step_limit':1536,'terminal_turn_limit':36}
        file=BOSS_DIR/'DEVELOPMENT_PROTOCOL.json'
        atomic_json(file,{**{k:original[k] for k in ('source_roster','response_model','repair_protocol','card_metadata',
            'base_diagnostic_protocol','development_sources','deck','card')},'at':utcnow(),'authority':phase['authority'],
            'inventory':phase['inventory'],'factual_journal':result['source_journal'],'fresh_schedule':cohort['previous_schedule'],
            'exclusion_index':previous['exclusion_index'],'runtime_bindings':[ref(ROOT/f) for f in RUNTIME],
            'simulation':settings,'runtime':{'development_seconds':9800,'source_download_seconds':1800,'fixture_seconds':420},
            'plans':'Frozen A action and same-turn A memory clone; Boss now on each public opposing bench serial; one legal highest-A-score non-ending non-Supporter setup action then Boss on that same target during this turn; no Boss throughout the turn under highest-A-score legal continuation. Arms share this legal panel. Unsupported plans are not selected. All branches use identical frozen A when unforced during the remainder of the current turn and the identical older global responder and rule continuation afterwards.',
            'measure':'First legal prompt per turn, at most two uniformly hashed turns per BO3, inverse opportunity weight. Six paired worlds across all arms. Uniform and HS2 posterior share the same public grid; only the weights differ. Isolated factual hand oracle is offline only. Selection seeds are disjoint from paired terminal scoring; no true future draws/prizes. Terminal labels score native game 1/.5/0 and keep censoring bounds. Replay outcomes describe what A did, never label alternate plans.',
            'disagreement':'Changed confirmed Boss target/presence or changed current-turn knockout or prize resolution. Ordering-only differences tracked separately. A BO3 count of detected disagreement in the hashed sample is a conservative lower bound on how many are affected across all eligible turns.',
            'analysis':{'bootstrap_replicates':20000,'bootstrap_seed':2026112384,'minimum_selection_coverage':.80,
                        'minimum_terminal_coverage':.8,'minimum_gain_vs_A':.025,'minimum_oracle_gain_vs_rule':.025,
                        'minimum_substantive_BO3':30,
                        'routing':'A public candidate can proceed to fresh validation if >=2.5 pp against A, positive censoring-inclusive interval, and coverage gates; predicted additionally needs positive paired interval over rule. If rule passes without a hand benefit, use rule and do not train. Otherwise require a practically positive offline factual-hand ceiling before directed response versus value diagnosis. If none passes, archive the negative development result without training or formal matches.'},
            'formal_if_independent_passes':{'fresh_BO3_per_arm':1640,'seat_balanced':True,'minimum_BO3_gain':.05,'positive_CI_lower':True}})
        used=state['budget_used']; p=policy['budget']
        if used['cpu_job_wall_hours']+(9800+420)/3600>p['cpu_job_wall_hours_max']-p['cpu_job_wall_hours_reserved_final']:
            raise ValueError('Development job exceeds the protected CPU budget')
        before=p['executed_research_experiments_max']; reserve=policy['stopping']['new_raw_research_runs_reserved_final']
        p['executed_research_experiments_max']=max(before,used['executed_research_experiments']+reserve+1)
        amendment=BOSS_DIR/'DEVELOPMENT_BUDGET.json'
        atomic_json(amendment,{'at':utcnow(),'protocol':ref(file),'from_raw_cap':before,'to_raw_cap':p['executed_research_experiments_max'],
            'only_new_job':'One serial CPU development job, with verified finite window and no GPU.',
            'final_reserves_preserved':True,'estimate_basis':'Three native small-grid checks completed in about 6–10 seconds per root with 3 worlds and up to 12 plans. Six-world grid up to 384 roots with extra hard finishing margin.'})
        atomic_json(AUTONOMY/'policy.json',policy)
        phase.update(status='development_fixture_admitted',inventory_protocol=phase['protocol'],protocol=ref(file),
                     budget_amendment=ref(amendment),analysis_runtime=ref(ROOT/'scripts/hs4_boss_report.py'))
        used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib']+=(file.stat().st_size+amendment.stat().st_size)/2**30
        state.update(current_phase='HS4_BOSS_DEVELOPMENT_REGISTERED',next_action='Check exact native frozen-A/Boss branch fixtures')
        save(state)
        print(json.dumps({'protocol':ref(file),'raw_cap':p['executed_research_experiments_max'],'paired_sources':192}),flush=True)


def fixture():
    import torch
    from scripts.hs4_boss_worker import run_source
    from scripts.hs4_pressure_probe import load_models

    began=time.monotonic(); torch.set_num_threads(1)
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); phase=state['forward_phases']['HS4']['boss']
        if phase['status']!='development_fixture_admitted':
            raise ValueError('No frozen Boss native acceptance ticket')
        cfg=read_json(verify(phase['protocol'])); settings=cfg['simulation']
        for binding in cfg['runtime_bindings']:
            verify(binding)
        roster=read_json(verify(cfg['source_roster'])); cohort=read_json(verify(cfg['development_sources']))
        schedule=read_json(verify(cohort['previous_schedule'])); context=load_models(cfg,roster,roster['windows_native'])
        facts={r['series_id']:r for r in map(json.loads,verify(cfg['factual_journal']).read_bytes().splitlines())}
        eligible=[]; shared=[]; tested=[]
        for subject in cohort['subjects']:
            fact=facts[subject['series_id']]
            selected=sorted(fact['roots'],key=lambda r:priority(f'HS4Boss:{settings["root_seed"]}:{fact["source_SHA256"]}:{r["step"]}'))[:2]
            eligible.append((subject,{record['route'] for record in selected}))
        fixtures=[]
        for route in ('now','later','none'):
            subject=next(row for row,routes in eligible if route in routes and row not in fixtures)
            fixtures.append(subject)

        def check():
            if time.monotonic()-began>=cfg['runtime']['fixture_seconds']:
                raise TimeoutError('Native Boss fixture finishing reserve')

        plans=Counter()
        with ZipFile(ROOT/cohort['archive']['path']) as archive:
            for subject in fixtures:
                start=time.monotonic()
                result=run_source(archive,subject,roster,schedule,context,settings,shared,check,facts[subject['series_id']])
                for root in result['roots']:
                    if root['statuses']['rule']!='complete' or root['statuses']['predicted']!='complete' or len(root['banks'])!=2:
                        raise ValueError('Native fixture failed to exercise common selection and both scoring banks')
                    for i,plan in enumerate(root['plans']):
                        if root['selection_plan_realizations'][str(i)]==settings['worlds']:
                            plans[plan[0]]+=1
                tested.append({'source':subject['series_id'],'roots':len(result['roots']),'parity_calls':result['A_parity_calls'],
                               'seconds':time.monotonic()-start})
        if len(tested)<2 or min(plans.get(k,0) for k in ('now','later','none'))<1:
            raise ValueError('Fixture did not execute all three Boss tactical routes')
        target=BOSS_DIR/'NATIVE_FIXTURE.json'
        atomic_json(target,{'at':utcnow(),'contract':phase['protocol'],'test_fixture_BO3':tested,'candidate_plans_fully_realized':dict(plans),
            'frozen_A_replay_and_recurrent_state_verified':True,'optimizer_steps':0,'fresh_holdout_opened':0,'seconds':time.monotonic()-began})
        phase.update(status='development_admitted',fixture=ref(target))
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=target.stat().st_size/2**30
        state.update(current_phase='HS4_BOSS_DEVELOPMENT_ADMITTED',next_action='Execute preregistered native Boss pairing')
        save(state)
        print(json.dumps(read_json(target)),flush=True)


def amend_ticket():
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); phase=state['forward_phases']['HS4']['boss']
        if phase['status']!='development_admitted' or phase['runs'] or 'development_ticket' in phase:
            raise ValueError('Only one presimulation measured ticket amendment is allowed')
        cfg=read_json(verify(phase['protocol']))
        tested=read_json(verify(phase['fixture']))['test_fixture_BO3']
        original=cfg['runtime']['development_seconds']
        measured=sum(r['seconds'] for r in tested)/sum(r['roots'] for r in tested)
        projected=ceil((1.30*measured*192*cfg['simulation']['max_roots_per_BO3']+600)/60)*60
        if projected<=original:
            return
        budget=read_json(AUTONOMY/'policy.json')['budget']
        if state['budget_used']['cpu_job_wall_hours']+projected/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']:
            raise ValueError('Measured Boss development ticket would consume protected reserves')
        clocks=BOSS_DIR/'DEVELOPMENT_TICKET.json'
        atomic_json(clocks,{'at':utcnow(),'protocol':phase['protocol'],'fixture':phase['fixture'],
            'original_seconds':original,'prospective_seconds':projected,'seconds_per_root_measured':measured,
            'basis':'Full native grid measured time × 384 fixed roots × 1.30 + 600 s ending reserve; issued before first remote load.',
            'CPU_GPU_storage_caps_preserved':True})
        phase['development_ticket']=ref(clocks)
        state['budget_used']['new_workspace_artifacts_gib']+=clocks.stat().st_size/2**30
        save(state)
        print(json.dumps(read_json(clocks)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('mode',choices=('register','fixture','amend-ticket','development'))
    mode=p.parse_args().mode
    if mode=='register':
        register()
    elif mode=='fixture':
        fixture()
    elif mode=='amend-ticket':
        amend_ticket()
    else:
        dispatch(mode,family='boss',directory=BOSS_DIR,worker=WORKER)
