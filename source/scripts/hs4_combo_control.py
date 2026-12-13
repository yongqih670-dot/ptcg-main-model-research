"""Freeze the high-pressure factorial, admit its fixture and run serial CPU cases."""
import argparse
from functools import partial
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,BASE,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,advance,dispatch,idle,original_archive

COMBO = BASE/'combo-20261123'
WORKER = 'scripts/hs4_combo_worker.py'
RUNTIME = (WORKER,'scripts/hs4_combo_report.py','scripts/hs4_pressure_source.py','scripts/hs4_pressure_probe.py',
           'scripts/hs4_diagnostic.py','scripts/hs4_response_fit.py','ptcg_lab/hs4_branch_value.py',
           'ptcg_lab/hs4_response_policy.py','ptcg_lab/hs4_repaired_prior.py','ptcg_lab/hs3_hand_reset.py',
           'ptcg_lab/hs4_hand_diagnostic.py','ptcg_lab/opponent_hand_search.py','ptcg_lab/hs2_predictor.py')


def journal(metrics):
    path = verify(metrics['source_journal'])
    return list(map(json.loads,path.read_bytes().splitlines()))


def register(created):
    started = time.monotonic()
    with exclusive(LOCK):
        state,policy = (read_json(AUTONOMY/f'{name}.json') for name in ('state','policy'))
        idle(state)
        hs4 = state['forward_phases']['HS4']
        pressure, value = hs4['pressure'],hs4['value']
        if 'combo' in hs4 or any(row['status']!='closed_holdout_gate_not_met' or row['goal']['status']!='complete' for row in (pressure,value)):
            raise ValueError('Prior pressure children are not both sealed or a combo already exists')
        response_contract = read_json(verify(pressure['forward_contract']))
        value_contract = read_json(verify(value['protocol']))
        for key in ('source_roster','card_metadata','response_model','base_diagnostic_protocol','repair_protocol'):
            if response_contract[key]!=value_contract[key]:
                raise ValueError('Single components did not share original ' + key)
        response_fit, value_fit = (read_json(verify(binding)) for binding in (pressure['pfit_metrics'],value['fit_metrics']))
        responder, score = response_fit['selected']['checkpoint'], value_fit['selected']['checkpoint']
        for binding in (responder,score,pressure['closure'],value['closure']):
            verify(binding)
        old_holdout = read_json(verify(value['holdout_metrics']))
        rows = journal(old_holdout)
        excluded = set(read_json(verify(value_contract['exclusion_index']))['keys'])
        older = journal(read_json(verify(pressure['pholdout_metrics'])))
        corpora = [read_json(verify(fit['corpus']))['sources'] for fit in (response_fit,value_fit)]
        probe = read_json(verify(read_json(verify(pressure['protocol']))['development_cohort']))['sources']
        for row in [*rows,*older,*probe,*corpora[0],*corpora[1]]:
            excluded.update(row[field] for field in ('source_SHA256','public_trajectory_SHA256'))
        old_source = read_json(verify(value['source_metrics']))
        old_archive = original_archive(value['runs']['source'])
        old_subjects = {row['series_id']:row for row in read_json(verify(old_source['slot_manifest']))['subjects']}
        candidates = [row for row in rows if len(row['roots'])>=2][:5]
        if len(rows)!=320 or len(candidates)!=5:
            raise ValueError('Expected a sealed 320-slot prior study and five existing high-pressure fixtures')
        if COMBO.exists():
            raise ValueError('Factorial activation directory already exists')
        COMBO.mkdir()
        path = COMBO/'FRESH_EXCLUSIONS.json'
        atomic_json(path,{'keys':sorted(excluded),'basis':'Completed component train/tune, earlier diagnosis and probe, pressure and value blind rows, and derived whole-BO3 public trajectory hashes'})
        sources = COMBO/'FRESH_A_SCHEDULE.json'
        old_schedule = read_json(verify(value_contract['fresh_schedule']))
        atomic_json(sources,{**old_schedule,'at':utcnow(),'previous_schedule':value_contract['fresh_schedule'],
                             'source_BO3':384,'policy_seed':2026112371,
                             'opponents':[{**row,'BO3':48} for row in old_schedule['opponents']]})
        fixture = COMBO/'FIXTURE_SOURCES.json'
        atomic_json(fixture,{'schedule':value_contract['fresh_schedule'],'archive':old_archive,
            'subjects':[{'slot':old_subjects[row['series_id']],'SHA256':row['source_SHA256'],'trajectory':row['public_trajectory_SHA256']} for row in candidates]})
        auth = COMBO/'AUTHORITY.json'
        atomic_json(auth,{'at':utcnow(),'thread_id':OWNER,'goal_created':created,
                         'authority':'Direct user instruction relayed from thread 00000000-0000-0000-0000-a44f3d805218. Combine both selected weights, use an independent five-arm leave-out, then formal BO3 only if passing. Adjust budget to measured need.',
                         'prior_components':[pressure['closure'],value['closure']]})
        protocol = COMBO/'PROTOCOL.json'
        doc = {k:value_contract[k] for k in ('source_roster','card_metadata','response_model','repair_protocol','base_diagnostic_protocol')}
        doc.update(at=utcnow(),authority=ref(auth),new_responder=responder,new_value=score,responder_parent=pressure['forward_contract'],
                   value_parent=value['protocol'],fresh_schedule=ref(sources),exclusion_index=ref(path),fixtures=ref(fixture),
                   runtime_bindings=[ref(ROOT/name) for name in RUNTIME],
                   arms={'A':'frozen A action alone','old':'original response + original scalar','response':'new response + original scalar',
                         'value':'original response + new scalar','combo':'new response + new scalar'},
                   selector={'worlds':8,'step_limit':128,'minimum_edge':.025,'minimum_ess':3,'wall_seconds_live':1.5,'world_seed':2026112372,
                             'condition':'Judge legal, other seat 1 or 2 prizes, acting seat more, and legal nonreset alternative and native token. Replay candidate A is retained on unavailable prior, incomplete grid or insufficient edge. All other calls follow frozen A.',
                             'offline_time':'Fixed worlds, action limits, and finite run deadline. The formal native actor also enforces a per-search 1.5 s wall clock.'},
                   holdout={'sources':384,'root_seed':2026112373,'paired_bootstrap_seed':2026112374,'bootstrap_replicates':20000,
                            'minimum_joint_selector_coverage':.8,'minimum_disagreement_terminal_coverage':.8,
                            'minimum_disagreement_source_BO3':30,'minimum_gain_vs_A':.025,'minimum_CI_lower_exclusive':0.,
                            'gates':'Primary isolated current-hand score: combo vs A point at least +2.5 pp and censoring-inclusive 95% lower >0. Also require positive lower vs dual-old, 30 disagreement BO3 against each gate comparator, 80% paired terminal coverage on disagreement and 80% joint search coverage. Singles and interaction descriptive, no tuning or resampling.',
                            'judges':'Each selected action gets identical independent terminal worlds and seeds under each frozen responder. Equal mixture of both held-fixed evaluator policies, with individual judges and public-bank sensitivity. Terminal outcomes 1/0.5/0. Only current hand may be factual in primary terminal bank. Unknown draws/prizes are resampled; selection is public only.',
                            'interaction':'combo - response - value + old on the same outcomes. Collapse identical actions before worst/best censoring. Bootstrap complete source BO3 within opponent and candidate seat.'},
                   formal={**value_contract['formal'],'arms':['frozen_A','combo'],'seed':2026112375,'report_gain_vs_old_value':False,
                           'primary':'Weighted combo minus frozen A BO3 score, minimum +5 pp and 95% lower >0, two arms 1640 each. Eight frozen opponents, seats balanced; fresh native unseeded starts, no claim of paired environments.'},
                   runtime={'source_seconds':9100,'holdout_seconds':7700,'source_download_seconds':2100,'fixture_seconds':420})
        atomic_json(protocol,doc)
        used = state['budget_used']
        p = policy['budget']
        if used['cpu_job_wall_hours']+(9100+7700+420)/3600>p['cpu_job_wall_hours_max']-p['cpu_job_wall_hours_reserved_final']:
            raise ValueError('The two preregistered jobs exceed the ordinary CPU reserve')
        old_raw = p['executed_research_experiments_max']
        reserve = policy['stopping']['new_raw_research_runs_reserved_final']
        p['executed_research_experiments_max'] = max(old_raw,used['executed_research_experiments']+reserve+2)
        budget = COMBO/'BUDGET_AMENDMENT.json'
        atomic_json(budget,{'at':utcnow(),'authority':ref(auth),'protocol':ref(protocol),'project_raw_before':old_raw,
            'project_raw_after':p['executed_research_experiments_max'],'gross_new_raws':['384 new frozen A sources','blind five-arm factorial'],
            'caps_for_CPU_GPU_disk_preserved':True,'final_raw_reserve':reserve,
            'basis':'320-source observed wall time and transfer scaled to 384; fixed double-response search and independent two-judge terminal scoring.'})
        atomic_json(AUTONOMY/'policy.json',policy)
        hs4['combo'] = {'authority':ref(auth),'protocol':ref(protocol),'budget_amendment':ref(budget),'runs':{},
            'status':'fixture_admitted','baseline_budget_used':dict(used),'goal':{'status':'active','created_unix':created,'thread_id':OWNER}}
        used['cpu_job_wall_hours'] += (time.monotonic()-started)/3600
        used['new_workspace_artifacts_gib'] += sum(f.stat().st_size for f in COMBO.iterdir())/2**30
        state.update(current_phase='HS4_COMBO_REGISTERED',next_action='Accept frozen component factorial on old native fixtures')
        save(state)
        print(json.dumps({'protocol':ref(protocol),'independent_BO3':384,'excluded_keys':len(excluded),
             'two_frozen_selected_heads':{'response':responder,'value':score},'raw_cap':p['executed_research_experiments_max']}),flush=True)


def fixture():
    import torch
    from ptcg_lab.hs4_branch_value import pressure_judge
    from scripts.hs4_combo_worker import ARMS,load_components,score_root,search_settings
    from scripts.hs4_diagnostic import analyze_source

    torch.set_num_threads(1)
    began = time.monotonic()
    with exclusive(LOCK):
        state = read_json(AUTONOMY/'state.json')
        idle(state)
        phase = state['forward_phases']['HS4']['combo']
        if phase['status']!='fixture_admitted':
            raise ValueError('Expected a registered, unopened factorial')
        contract = read_json(verify(phase['protocol']))
        for binding in contract['runtime_bindings']:
            verify(binding)
        roster = read_json(verify(contract['source_roster']))
        setup = read_json(verify(contract['fixtures']))
        schedule = read_json(verify(setup['schedule']))
        repair,spec,engine,predictor,responders,value = load_components(contract,roster,roster['windows_native'])
        settings = search_settings(contract)
        scores = partial(score_root,responders=responders,value=value)
        calls = coverage = changed = 0
        shared,rows = [],[]

        def check():
            if time.monotonic()-began>=contract['runtime']['fixture_seconds']:
                raise TimeoutError('Local factorial fixture exceeded its bound')

        def checked(*args,**kwargs):
            obs,token,actions,baseline = args[1:5]
            if not pressure_judge(obs):
                raise ValueError('Sampled replay root and production pressure predicate differ')
            full = scores(*args,**kwargs)
            null = scores(*args[:2],None,*args[3:],**kwargs)
            if any(action!=actions.index(baseline) for action in null['choices'].values()) or null['banks']:
                raise ValueError('Missing token did not return frozen A')
            return full

        with ZipFile(ROOT/setup['archive']['path']) as archive:
            for item in setup['subjects']:
                row = analyze_source([archive],item['slot'],{**roster,'policy_seed':schedule['policy_seed']},spec,engine,
                    predictor,settings,check,False,shared,repair,root_scorer=checked,
                    root_seed=contract['holdout']['root_seed'],pressure_only=True)
                if row['source_SHA256']!=item['SHA256'] or row['public_trajectory_SHA256']!=item['trajectory']:
                    raise ValueError('Development-only fixture bytes differed')
                rows.append(row)
                calls += row['parity_calls']
                for root in row['roots']:
                    if set(root['selector_status'])!=set(ARMS):
                        raise ValueError('Factorial arm panel differs')
                    if all(status=='complete' for status in root['selector_status'].values()):
                        coverage += 1
                        changed += len(set(root['choices'].values()))>1
                        if not root.get('selection_eval_rng_disjoint') or len(root['banks'])!=4:
                            raise ValueError('Current-hand/public scorer or paired responder cells are missing')
        if coverage<10 or not changed or calls<100:
            raise ValueError('Factorial native fixture did not establish paired behavior')
        result = COMBO/'NATIVE_FIXTURE.json'
        atomic_json(result,{'at':utcnow(),'contract':phase['protocol'],'development_BO3':len(rows),'native_joint_roots':coverage,
            'action_disagreement_roots':changed,'exact_A_replay_calls':calls,'fresh_reads':0,'optimizer_steps':0})
        phase.update(status='source_admitted',fixture=ref(result),analysis_runtime=ref(ROOT/'scripts/hs4_combo_report.py'))
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-began)/3600
        state['budget_used']['new_workspace_artifacts_gib'] += result.stat().st_size/2**30
        state.update(current_phase='HS4_COMBO_SOURCE_ADMITTED',next_action='Collect all fresh frozen-A sources')
        save(state)
        print(json.dumps(read_json(result)),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','fixture','source','advance','holdout'))
    p.add_argument('--goal-created',type=int)
    args = p.parse_args()
    if args.mode=='register':
        if not args.goal_created:
            p.error('Active Goal creation timestamp required')
        register(args.goal_created)
    elif args.mode=='fixture':
        fixture()
    elif args.mode=='advance':
        advance('combo')
    else:
        dispatch(args.mode,family='combo',directory=COMBO,worker=WORKER)
