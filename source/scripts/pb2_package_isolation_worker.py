"""Reproduce both archived package errors and check the same public inputs in IPC."""
from pathlib import Path
import os,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    path=ROOT/p['fixed_observations']['path'];assert sha256(path)==p['fixed_observations']['sha256'];data=read_json(path)
    import torch
    torch.set_num_threads(1)
    from ptcg_lab.token_features import TokenFeatures
    from ptcg_lab.public_agent import create_agent
    from ptcg_lab.isolated_policy import IsolatedPolicy
    from ptcg_lab.agents import validate_action
    TokenFeatures(ROOT/data['parent']['path'])
    expected_expanded_root=Path(sys.modules['ptcg'].__file__).resolve().parents[1]
    rows=[]
    for fixture in data['fixtures']:
        spec=data['opponents'][fixture['opponent_id']];obs=fixture['observation'];seat=fixture['physical_seat'];seed=fixture['policy_seed']
        agent=create_agent(spec,None,seat,seed)
        try:
            try:agent.choose(obs)
            except RuntimeError as error:
                assert fixture['expected_old_exception'] in str(error);original_error=str(error)
            else:raise AssertionError('Archived conflict no longer reproduces under the original shared-process loader')
        finally:agent.close()
        proxy=IsolatedPolicy(spec,None,seat,seed)
        try:
            action=proxy(obs);validate_action(obs,action);assert proxy.invalid==0
            action_proof=proxy.last_action_proof
            assert Path(action_proof['package_root']).resolve()==(ROOT/spec['path']).resolve()
            assert Path(sys.modules['ptcg'].__file__).resolve().parents[1]==expected_expanded_root
            rows.append({'source_series_id':fixture['source_series_id'],'opponent_id':fixture['opponent_id'],
                'original_shared_process_error':original_error,'isolated_action':action,'valid_action':True,
                'child_action_proof':action_proof,'same_frozen_policy_identity':proxy.identity,
                'expanded_package_in_parent_unchanged':True})
        finally:proxy.close()
    assert len(rows)==2 and not torch.cuda.is_initialized()
    result={'at':utcnow(),'complete':True,'engineering_only':True,'original_conflicts_reproduced':2,
      'same_public_input_isolated_actions_legal':2,'rows':rows,'fixed_observations':p['fixed_observations'],
      'source_bindings':p['source_bindings'],'new_native_BO3':0,'new_optimizer_steps':0,'scientific_credit':0,
      'same_weights_decks_original_actor_code_precision_seed_and_round_state':True,
      'original_guards_retained_and_not_relaxed':True,'CUDA_initialized':False}
    output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True);atomic_json(output/'PACKAGE_PROCESS_ISOLATION_ACCEPTED.json',result)
    atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        z.write(output/'PACKAGE_PROCESS_ISOLATION_ACCEPTED.json',(output/'PACKAGE_PROCESS_ISOLATION_ACCEPTED.json').relative_to(ROOT).as_posix())

if __name__=='__main__':main()
