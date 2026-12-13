"""Run one unscored native BO3 per HS3 arm on the returned shared head."""
from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import torch
from ptcg_lab import evaluate
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

BASE = ROOT/'research/autonomy/activations/HS3-hand-reset-20261121'


def ref(path):
    return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def endpoint_specs(design, library):
    template = read_json(ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116/search/SEARCH_TEMPLATE_FROZEN.json')
    budget = design['common_search']
    params = {'kind':'hs3_local_reset_search','base':design['D_original'],
              'opponent_deck_priors':template['search_spec']['opponent_deck_priors'],
              'head':ref(BASE/'SHARED_BRANCH_HEAD.pt'),'training_protocol':design['training_protocol'],
              'predictor':template['predictor'],'paired_library':ref(library),
              'worlds':budget['worlds'],'step_limit':budget['max_steps_per_branch'],
              'grid_wall_seconds':budget['grid_wall_seconds'],'minimum_edge':budget['minimum_score_edge'],
              'minimum_ess':budget['minimum_shared_posterior_ess']}
    return {'A':design['D_original'], 'B':{**params,'id':'HS3-B','posterior_mode':'uniform'},
            'C':{**params,'id':'HS3-C','posterior_mode':'posterior'}}


def main():
    start = time.monotonic()
    torch.set_num_threads(1)
    design = read_json(BASE/'FRESH_BO3_COMPARISON_DESIGN.json')
    s = read_json(ROOT/'research/autonomy/state.json')
    assert s['forward_phases']['HS3']['status']=='training_complete' and not s['active_run_id']
    library = BASE/'dev-native/hs3_pair.dll'
    agents = endpoint_specs(design,library)
    panel = read_json(ROOT/design['same_panel_definition']['path'])
    opponent = panel['opponents'][sorted(panel['opponents'])[0]]['policy']
    # This fixture uses separate policy seeds and output folders. Its native
    # episodes are never read by the formal evaluation recovery code.
    receipt = BASE/'WINDOWS_ENDPOINT_WIRING_SMOKE.json'
    assert not receipt.exists()
    completed = []
    for arm, agent in agents.items():
        output = BASE/'endpoint-smoke'/arm
        output.mkdir(parents=True,exist_ok=False)
        make = evaluate.load_official(output)
        cfg = {'candidate':agent,'reference':opponent,'policy_seed':2026112191,
               'cell_id':agent['id']+'__'+opponent['id'],'reference_process_isolation':True,
               'save_all_replays':True,'PF1_stream_replay':True}
        started = time.monotonic()
        row = evaluate.play_series(make,cfg,0,output)
        diag = row['policy_diagnostics'][0]
        summary = {'arm':arm,'time_seconds':time.monotonic()-started,'statuses':row['statuses'],
                   'invalid_actions':row['policy_invalid_count'],'error':row['error'],
                   'diagnostics':diag,'row':ref(output/'results/00000.json')}
        completed.append(summary)
        assert row['statuses']==['DONE','DONE'] and not row['error'] and not row['policy_invalid_count']
    atomic_json(receipt,{'at':utcnow(),'same_HS3_head_B_and_C':agents['B']['head']==agents['C']['head'],
                         'pilot_only_not_formal_evaluation':True,'formal_BO3':0,
                         'comparison_script_wall_seconds':time.monotonic()-start,'arms':completed})
    print(json.dumps({'passed':True,'elapsed_seconds':time.monotonic()-start,'pilot_arms':[
        {'arm':row['arm'],'time_seconds':row['time_seconds'],'statuses':row['statuses'],
         'counts':[x['HS3'] for x in row['diagnostics'] if 'HS3' in x]} for row in completed]}),flush=True)


if __name__=='__main__':
    main()
