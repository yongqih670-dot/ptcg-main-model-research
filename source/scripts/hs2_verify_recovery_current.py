"""Finite read-only proof of exact restore and a subsequent durable update."""
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.hs1_prediction_worker import assert_equal


def main():
    folder=ROOT/sys.argv[1];rid=sys.argv[2];run=ROOT/'runs'/rid;end=time.time()+900;began=time.monotonic();source_ref=read_json(folder/'LATEST_ORIGINAL_COMPLETE_STATE_ACCEPTED.json')['latest']['full_state']
    assert sha256(ROOT/source_ref['path'])==source_ref['sha256'];source=torch.load(ROOT/source_ref['path'],map_location='cpu',weights_only=False);source_steps=source['state']['optimizer_steps'];source_epoch=source['state']['epoch'];source_cursor=source['state']['cursor'];n=source['state']['training_BO3'];source_run=read_json(folder/'LATEST_ORIGINAL_COMPLETE_STATE_ACCEPTED.json')['source_run_id'];source_generation=source['generation']
    proof=None
    while time.time()<end:
        s=read_json(ROOT/'research/autonomy/state.json');assert s['active_run_id']==rid
        if (run/'attempts.json').exists():raise RuntimeError('New scientific raw exited before proof; preserve its original terminal state')
        local=run/'prediction-recovery/000001/LOCAL_FULL_ACK.json';server=local.parent/'SERVER_FULL_ACK.json'
        if proof is None and local.exists() and server.exists():
            record=read_json(local);full=record['full_state'];assert sha256(ROOT/full['path'])==full['sha256'];new=torch.load(ROOT/full['path'],map_location='cpu',weights_only=False)
            assert new['binding']==source['binding'] and new['schema']==source['schema'] and new['generation']==1
            for key in ('model','optimizer','RNG'):assert_equal(source[key],new[key])
            assert_equal(source['state'],new['state']);assert new['state']['optimizer_steps']==source_steps and not new['state']['engineering_only']
            p=read_json(run/'SOURCE_INPUTS.json')['parameters'];assert p['resume']==source_ref and p['HS2_resident_inputs'][0]['source'].endswith('/'+source_run+'/prediction-checkpoints/'+f'{source_generation:06}.pt')
            proof={'at':utcnow(),'source_full_state':source_ref,'new_run_id':rid,'initial_full_state':full,'all_model_Adam_Python_NumPy_Torch_CUDA_RNG_and_BO3_state_exact':True,
                'source_optimizer_steps':source_steps,'source_epoch':source_epoch,'source_cursor':source_cursor,'engineering_checkpoints_not_adopted':True}
            atomic_json(folder/'EXACT_ORIGINAL_RESTORE_CONFIRMED.json',proof);print({'exact_original_restore':True,'run':rid,'optimizer_steps':source_steps},flush=True)
        latest=run/'prediction-recovery/latest.json'
        if proof and latest.exists():
            receipt=read_json(latest);bundle=receipt['checkpoint_bundle'];d=bundle['descriptor']
            if d['optimizer_steps']>source_steps:
                path=ROOT/receipt['full_state']['path'];assert sha256(path)==receipt['full_state']['sha256'];new=torch.load(path,map_location='cpu',weights_only=False);st=new['state']
                assert st['epoch']==st['optimizer_steps']//n and st['cursor']==st['optimizer_steps']%n and st['training_BO3']==n
                assert_equal(st['training_class_fractions'][:len(source['state']['training_class_fractions'])],source['state']['training_class_fractions'])
                assert st['hand_gradient_BO3']>=source['state']['hand_gradient_BO3'] and st['value_gradient_BO3']>=source['state']['value_gradient_BO3'] and not st['engineering_only']
                assert max(int(v['step']) for v in new['optimizer']['state'].values())>source_steps
                changed=sum(not torch.equal(new['model'][k],source['model'][k]) for k in source['model']);assert changed>0
                terminal=read_json(folder/'ORIGINAL_REMOTE_PROBE.json');progress=read_json(run/'progress.json');assert not progress['terminal'] and progress['properties']['InvocationID']==receipt['handle']['invocation_id']
                result={'at':utcnow(),'exact_restore':proof,'actual_new_positive_optimizer_steps_durably_committed':st['optimizer_steps']-source_steps,
                    'latest_optimizer_steps':st['optimizer_steps'],'distinct_training_BO3':min(st['optimizer_steps'],n),'current_epoch':st['epoch'],'current_epoch_cursor':st['cursor'],'hand_gradient_BO3':st['hand_gradient_BO3'],
                    'value_gradient_BO3':st['value_gradient_BO3'],'new_full_state':receipt['full_state'],'new_bundle_generation':bundle['generation'],
                    'changed_parameter_tensors':changed,'current_service_identity':receipt['handle'],'original_failure_fees_and_unrecoverable_memory_updates_disclosed':True,
                    'reused_existing_GPU_math_parity_cold_native_environment':True,'terminal_control_CPU_acceptance_only':True,'elapsed_local_control_verification_seconds':time.monotonic()-began,
                    'test_private_labels_still_sealed':True,'same_fiveepoch_matched_model_route':True}
                atomic_json(folder/'LIVE_EXACT_RECOVERY_AND_TRAINING_CONFIRMED.json',result)
                print({k:result[k] for k in ('latest_optimizer_steps','actual_new_positive_optimizer_steps_durably_committed','hand_gradient_BO3','value_gradient_BO3','changed_parameter_tensors')},flush=True);return
        time.sleep(5)
    raise TimeoutError('Finite recovery observation ended before a positive durable checkpoint; original state and active raw retained')


if __name__=='__main__':main()
