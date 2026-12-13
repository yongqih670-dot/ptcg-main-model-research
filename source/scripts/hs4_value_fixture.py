"""Development-only native pressure value acceptance and disposable fitting."""
from functools import partial
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs4_branch_value import BranchValue
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.fo_v2.durable import exclusive
from scripts.hs4_diagnostic import analyze_source
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK, VALUE, idle
from scripts.hs4_value_worker import fit_model, score_root


def main():
    started = time.monotonic()
    torch.set_num_threads(1)
    with exclusive(LOCK):
        state = read_json(AUTONOMY/'state.json')
        idle(state)
        hs4 = state['forward_phases']['HS4']
        phase = hs4['value']
        if phase['status']!='fixture_admitted':
            raise ValueError('No authorized native pressure value fixture')
        contract = read_json(verify(phase['protocol']))
        for binding in contract['runtime_bindings']:
            verify(binding)
        roster = read_json(verify(contract['source_roster']))
        development = read_json(verify(contract['development_sources']))
        pressure_run = hs4['pressure']['runs']['source']
        if development['archives'][-1]['path'] != f'runs/{pressure_run}/artifacts.zip':
            raise ValueError('Fixture must use the already opened previous pressure source cohort')
        prior_log = read_json(verify(hs4['pressure']['pholdout_metrics']))['source_journal']
        known = [row['series_id'] for row in map(json.loads,verify(prior_log).read_bytes().splitlines())
                 if len(row['roots']) >= 2]
        fixture = [s for s in development['subjects'] if s['partition']=='tune' and s['series_id'] in known[:4]]
        if len(fixture)!=4:
            raise ValueError('Four actual high-pressure fixture BO3 are required')
        repair, spec, engine, predictor, responder = load_models(contract, roster, roster['windows_native'])
        settings = read_json(verify(contract['base_diagnostic_protocol']))
        settings.update(repair=read_json(verify(contract['repair_protocol']))['repair'],selector_arms=['old','new'],
                        value_seed=contract['fit']['world_seed'])
        model = BranchValue().eval()
        limit = started+contract['runtime']['local_fixture_seconds']

        def check():
            if time.monotonic() >= limit:
                raise TimeoutError('Native fixture exceeded its local bounds')

        root_shared, development_records, feature_groups = [], [], {}
        positive = compared = parity = 0
        with ZipFile(ROOT/development['archives'][-1]['path']) as archive:
            for i, subject in enumerate(fixture):
                items = []
                def scorer(*args, **kwargs):
                    nonlocal compared
                    old = score_root(*args, **kwargs, responder=responder, model=None, examples=items)
                    new = score_root(*args, **kwargs, responder=responder, model=model, examples=[])
                    if old['choices']!=new['choices'] or old.get('selection_scores')!=new.get('selection_scores'):
                        raise ValueError('Zero correction changed the old search scores or selected action')
                    if old['ranking'].get('current_hand')!=new['ranking'].get('current_hand'):
                        raise ValueError('Using the revised scorer changed the frozen paired terminal oracle')
                    compared += int(bool(old.get('selection_eval_rng_disjoint')))
                    return old

                record = analyze_source([archive],{**subject,'partition':'fit' if i<2 else 'tune'},
                    {**roster,'policy_seed':subject['actor_seed']},spec,engine,predictor,settings,check,False,
                    root_shared,repair,root_scorer=scorer,root_seed=contract['fit']['root_seed'],pressure_only=True)
                if record['source_SHA256']!=subject['expected_source_SHA256'] or record['public_trajectory_SHA256']!=subject['expected_public_trajectory_SHA256']:
                    raise ValueError('Native fixture source hash differs')
                parity += record['parity_calls']
                positive += sum(int((item[-1]!=0).sum()) for item in items)
                development_records.append(record)
                feature_groups[record['source_SHA256']] = items
        if compared<8 or positive<4:
            raise ValueError('Native fixtures did not exercise enough non-tied terminal pairs')
        out = VALUE/'fixture'
        out.mkdir()
        journal = out/'FIXTURE_JOURNAL.json'
        atomic_json(journal,development_records)
        disposable = {**contract,'self_ref':phase['protocol'],
                      'fit':{**contract['fit'],'epochs':1,'minimum_fit_roots':1,'minimum_tune_roots':1}}
        fit = fit_model(disposable,development_records,feature_groups,ref(journal),out,lambda _:None,time.time()+max(1,limit-time.monotonic()))
        result = VALUE/'NATIVE_FIXTURE.json'
        atomic_json(result,{'at':utcnow(),'protocol':phase['protocol'],'fixture_BO3':len(fixture),'native_grid_comparisons':compared,
            'exact_A_parity_calls':parity,'nonzero_paired_differences':positive,'disposable_optimizer_steps':fit['optimizer_steps'],
            'fixture_fit_metric':fit,'checkpoint_used_for_science':False,'fresh_holdout_reads':0,'worker':ref(Path(__file__).resolve())})
        phase.update(status='fit_admitted',fixture=ref(result))
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib'] += (sum(p.stat().st_size for p in out.rglob('*') if p.is_file())+result.stat().st_size)/2**30
        state.update(current_phase='HS4_VALUE_FIT_ADMITTED',next_action='Start paired branch ranker fit on frozen development sources')
        save(state)
        print(json.dumps({'fixture':ref(result),'exact_A_parity_calls':parity,'native_grid_comparisons':compared,
                          'nonzero_differences':positive,'disposable_steps':fit['optimizer_steps']}),flush=True)


if __name__=='__main__':
    main()
