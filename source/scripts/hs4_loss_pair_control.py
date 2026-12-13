"""Register, admit and archive the frozen-A single-action counterfactuals."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_loss_control import LOSS,SOURCE_WORKER
from scripts.hs4_loss_pair_report import EVALUATORS,report
from scripts.hs4_register import AUTONOMY,priority,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,dispatch,idle

REPORT='scripts/hs4_loss_pair_report.py'
RUNTIME=(SOURCE_WORKER,REPORT,'scripts/hs4_boss_worker.py','scripts/hs4_pressure_probe.py',
    'scripts/hs4_diagnostic.py','scripts/hs4_response_fit.py','scripts/hs4_value_control.py',
    'scripts/pb2_hdd4_artifact_job.py','ptcg_lab/hs4_loss_choices.py','ptcg_lab/hs4_repaired_prior.py',
    'ptcg_lab/hs3_hand_reset.py','ptcg_lab/hs4_response_policy.py','ptcg_lab/tr17_memory_agent.py',
    'ptcg_lab/opponent_hand_search.py','ptcg_lab/hs1_search_agent.py')


def load():
    state=read_json(AUTONOMY/'state.json'); idle(state)
    return state,state['forward_phases']['HS4']['losses']


def publish(state,stage,next_action,began,files):
    used=state['budget_used']
    used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
    used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    state.update(current_phase='HS4_LOSSES_'+stage,next_action=next_action)
    save(state)


def register():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='screen_archived':
            raise ValueError('Expected the complete frozen factual census')
        original=read_json(verify(phase['protocol']))
        screen=read_json(verify(phase['screen'])); panel=read_json(verify(phase['paired_sources']))
        if (screen['ranked_for_native']!=panel['selected_mechanisms'] or panel['protocol']!=phase['protocol']
                or screen['development_BO3']!=original['development_split']['BO3'] or screen['fresh_validation_opened']):
            raise ValueError('Pairing panel differs from the completed frozen screen')
        files=[]; target=LOSS/'PAIR_PROTOCOL.json'
        atomic_json(target,{**original,'at':utcnow(),'original_protocol':phase['protocol'],'screen_result':phase['screen'],
            'paired_sources':phase['paired_sources'],'runtime_bindings':[ref(ROOT/name) for name in RUNTIME],
            'pair_analysis':{'bootstrap_replicates':10000,'bootstrap_seed':2026112413,'familywise_alpha':.05,
                'preregistered_comparisons':original['screen']['paired_max_mechanisms'],
                'fixture_ceiling_seconds':300,'evaluators':list(EVALUATORS),
                'primary':'Equal weight for the frozen old response and rules response. Game WDL difference within the same simulated world, then equal source BO3 weight within each matchup and seat, renormalizing the frozen roster over present cells. Both sensitivity estimates must have positive point estimates.',
                'resampling':'Resample entire original BO3 within opponent and seat. Terminal-complete pairs drive the primary point and adjusted cluster interval; require at least 80% paired terminal and native coverage and report worst/best censoring bounds on the full fixed panel.',
                'selection':'Only among all-passing mechanisms, select the largest multiplicity-adjusted lower endpoint, then point difference and stable name. A factual association is never a policy input. No reopening or enlarging this native cohort after scoring.',
                'short_windows':'Supplemental complete pair deltas for A in its original turn and turn+2 and opponent in turn+1. A game ending early contributes no later events. Native-game scores are conditional on triggered public positions.'}})
        files.append(target)
        phase.update(protocol=ref(target),original_screen_protocol=phase['protocol'],analysis_runtime=ref(ROOT/REPORT))
        if panel['selected_mechanisms']:
            policy=read_json(AUTONOMY/'policy.json'); budget=policy['budget']; used=state['budget_used']
            required=original['runtime']['development_seconds']+300
            if used['cpu_job_wall_hours']+required/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']:
                raise ValueError('Fixed native work exceeds ordinary CPU headroom')
            previous=budget['executed_research_experiments_max']; reserve=policy['stopping']['new_raw_research_runs_reserved_final']
            cap=max(previous,used['executed_research_experiments']+reserve+1)
            budget['executed_research_experiments_max']=cap
            amendment=LOSS/'PAIR_BUDGET.json'
            atomic_json(amendment,{'at':utcnow(),'authority':phase['authority'],'protocol':phase['protocol'],
                'raw_before':previous,'raw_after':cap,'protected_raws':reserve,
                'bounds_seconds':{'local_fixture':300,'one_owned_CPU_job':original['runtime']['development_seconds']},
                'basis':'At most 216 one-move roots with 32 branches per root, finite verification and archive allowance. Only one owned CPU job.',
                'other_policy_budget_fields_unchanged':True})
            atomic_json(AUTONOMY/'policy.json',policy)
            phase.update(status='development_fixture_admitted',budget_amendment=ref(amendment))
            files.append(amendment)
        else:
            phase['status']='no_native_admitted'
        publish(state,'PAIR_REGISTERED','Run the registered native fixture or archive lack of support',began,files)
        print(json.dumps({'protocol':phase['protocol'],'status':phase['status'],'planned':screen['paired_root_counts']}),flush=True)


def fixture():
    import torch
    from scripts.hs4_loss_worker import run_source
    from scripts.hs4_pressure_probe import load_models

    began=time.monotonic(); torch.set_num_threads(1)
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='development_fixture_admitted':
            raise ValueError('No frozen native fixture slot')
        cfg=read_json(verify(phase['protocol'])); roster=read_json(verify(cfg['source_roster']))
        for binding in cfg['runtime_bindings']:
            verify(binding)
        panel=read_json(verify(cfg['paired_sources']))
        context=load_models(cfg,roster,roster['windows_native']); shared=[]; tested=[]
        def check():
            if time.monotonic()-began>=cfg['pair_analysis']['fixture_ceiling_seconds']:
                raise TimeoutError('Native fixture hit its finite ceiling')
        with ExitStack() as stack:
            archives=[stack.enter_context(ZipFile(ROOT/b['path'])) for b in panel['archives']]
            for name in panel['selected_mechanisms']:
                subjects=[s for s in panel['subjects'] if any(r['mechanism']==name for r in s['roots'])]
                cases=sorted(subjects,key=lambda s:priority('loss-pair-fixture:'+name+':'+s['source_SHA256']))[:3]
                for s in cases:
                    root=next(r for r in s['roots'] if r['mechanism']==name)
                    started=time.monotonic()
                    row=run_source(archives,{**s,'roots':[root]},roster,context,cfg['native'],shared,check)
                    record=row['roots'][0]; banks=record['banks']
                    grid={k:sum(x['terminal_score'] is not None and y['terminal_score'] is not None
                                for x,y in zip(v['A'],v['alternative'],strict=True)) for k,v in banks.items()}
                    tested.append({'mechanism':name,'source_SHA256':s['source_SHA256'],'step':root['step'],
                        'status':record['status'],'terminal_pairs_by_evaluator':grid,'A_parity_calls':row['A_parity_calls'],
                        'seconds':time.monotonic()-started})
                    if record['status']=='complete' and len(grid)==len(EVALUATORS) and min(grid.values())>0:
                        break
                else:
                    raise ValueError('No exact executed pair for the '+name+' engineering fixture')
        target=LOSS/'NATIVE_FIXTURE.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'fixtures':tested,
            'frozen_A_replay_and_recurrent_state_verified':True,'fresh_holdout_opened':0,'optimizer_steps':0,'seconds':time.monotonic()-began})
        phase.update(status='development_admitted',fixture=ref(target))
        publish(state,'DEVELOPMENT_ADMITTED','Execute the sealed one-action native panel',began,[target])
        print(json.dumps(read_json(target)),flush=True)


def analyze():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status'] not in ('development_archived','no_native_admitted'):
            raise ValueError('There is no sealed native panel for analysis')
        cfg=read_json(verify(phase['protocol'])); verify(phase['analysis_runtime'])
        roster=read_json(verify(cfg['source_roster'])); panel=read_json(verify(cfg['paired_sources']))
        if phase['status']=='development_archived':
            metrics=read_json(verify(phase['development_metrics']))
            roots=sum(len(s['roots']) for s in panel['subjects'])
            if (not metrics['complete'] or metrics['protocol']!=phase['protocol'] or metrics['sources']!=len(panel['subjects'])
                    or metrics['roots']!=roots or any(metrics[k] for k in ('optimizer_steps','fresh_holdout_opened','formal_BO3'))):
                raise ValueError('Counterfactual run invalid or protocol mismatch')
            data=report(panel,verify(metrics['source_journal']),cfg,roster)
        else:
            data={'mechanisms':{},'one_mechanism_selected':None,'fresh_holdout_opened':0,'formal_BO3':0}
        target=LOSS/'PAIR_RESULTS.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'metrics':phase.get('development_metrics'),**data})
        selected=data['one_mechanism_selected']
        phase.update(status='one_mechanism_admitted' if selected else 'no_component_admitted',pair_results=ref(target))
        publish(state,phase['status'].upper(),'Freeze one minimal candidate and a fresh source split' if selected else 'Archive the ranked factual and paired evidence',began,[target])
        print(json.dumps({'pair_results':ref(target),'one_mechanism_selected':selected,'gates':{k:v['gates'] for k,v in data['mechanisms'].items()}}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('register','fixture','development','analyze'))
    mode=parser.parse_args().mode
    if mode=='development':
        dispatch(mode,family='losses',directory=LOSS,worker=SOURCE_WORKER)
    else:
        {'register':register,'fixture':fixture,'analyze':analyze}[mode]()
