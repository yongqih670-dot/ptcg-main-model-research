"""Complete only missing original recovery bytes; do not restart any service."""
from pathlib import Path
import json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.hs1_prediction import seed_for
from pb2_remote_transport import bounded_rpc
from hs2_prediction_recovery import callback
from ptcg_lab.storage_profile import ACTIVE


def main():
    folder=ROOT/sys.argv[1];rid=sys.argv[2];run=ROOT/'runs'/rid
    original=read_json(folder/'ORIGINAL_REMOTE_PROBE.json');assert original['terminal'] and not original['owned_cgroup_PIDs']
    handle=read_json(run/'remote-job.json');p=read_json(run/'SOURCE_INPUTS.json')['parameters'];binding={k:p[k] for k in ('protocol','data_index','training_deck_prior','model_protocol','training_source_hashes','cache_binding')};binding['variant']='large'
    deadline=min(p['deadline_unix'],time.time()+1200);config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    receive=callback(config,run,binding,deadline);job=ACTIVE+'/jobs/'+rid;verified=[];missing=[]
    def rpc(code,timeout):return bounded_rpc(config,code,folder,deadline,timeout,False)
    for point in original['checkpoint_inventory']:
        generation=point['generation'];d=point['descriptor'];assert d['binding']==binding and point['full_sha256']==d['checkpoint_sha256'] and point['full_bytes']==d['checkpoint_bytes']
        path=run/'prediction-recovery'/f'{generation:06}'/'state.pt';ack=path.parent/'SERVER_FULL_ACK.json'
        if not (path.exists() and ack.exists()):
            bundle={'generation':generation,'relative_path':f'prediction-checkpoints/{generation:06}.zip','bytes':point['zip_bytes'],'sha256':point['zip_sha256'],'descriptor':d}
            receive({'progress':{'checkpoint_bundle':bundle}},job,handle,rpc);missing.append(generation)
        assert sha256(path)==point['full_sha256'] and sha256(path.parent/'bundle.zip')==point['zip_sha256']
        receipt=read_json(ack);assert receipt['checkpoint_bundle']['descriptor']==d
        verified.append({'generation':generation,'optimizer_steps':d['optimizer_steps'],'full_state':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)},'terminal_support_late_ACK':point['server_ack'] is None})
    latest=verified[-1];source=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False);st=source['state']
    assert source['schema']=='HS2_prediction_complete_state_v1' and source['binding']==binding and source['generation']==latest['generation']
    assert not st['engineering_only'] and st['variant']=='large' and st['optimizer_steps']==original['checkpoint_inventory'][-1]['descriptor']['optimizer_steps']
    steps=st['optimizer_steps'];epoch=st['epoch'];cursor=st['cursor']
    protocol=read_json(ROOT/p['model_protocol']['path']);n=protocol['training_BO3'];assert n==12525 and st['training_BO3']==n
    assert steps==epoch*n+cursor and len(st['training_class_fractions'])==min(steps,n)
    assert st['validation_cursor']==0 and not st['validation_rows']
    if epoch>0:assert st['best'] is not None and len(st['epochs'])==epoch and len(st['best']['state']['validation_rows'])==800
    order=sorted(v['episode_id'] for v in read_json(ROOT/p['data_index']['path'])['sources'] if v['status']=='aligned' and v['partition']=='train' and v['summary']['training_frames']>0)
    import random
    random.Random(seed_for(2026111701,epoch)).shuffle(order);assert len(order)==n and len(set(order[:cursor]))==cursor
    assert all(torch.isfinite(t).all() for t in source['model'].values())
    for value in source['optimizer']['state'].values():assert all(not isinstance(t,torch.Tensor) or torch.isfinite(t).all() for t in value.values())
    assert max(int(v['step']) for v in source['optimizer']['state'].values())==steps
    assert set(source['RNG'])=={'python','numpy','torch','CUDA'} and len(source['RNG']['CUDA'])==1
    for entry in binding['training_source_hashes']:assert sha256(ROOT/entry['path'])==entry['sha256']
    result={'at':utcnow(),'accepted_latest_complete_original_state':True,'source_run_id':rid,'latest':latest,'previous':verified[-2],
        'all_full_hash_verified_points':verified,'missing_generations_completed':missing,'complete_model_Adam_all_RNG_BO3_cursor_preserved':True,
        'epoch':st['epoch'],'optimizer_steps':steps,'distinct_successfully_optimized_training_BO3':min(steps,n),'training_BO3':n,
        'hand_gradient_BO3':st['hand_gradient_BO3'],'value_gradient_BO3':st['value_gradient_BO3'],'next_training_episode_id':order[cursor],
        'last_native_progress_optimizer_steps':original['progress.json']['optimizer_steps_live'],
        'uncheckpointed_memory_updates_unrecoverable_and_not_credited':original['progress.json']['optimizer_steps_live']-steps,
        'late_terminal_ACKs_do_not_retroactively_pass_original800s_job':True,'science_model_math_and_environment_unchanged':True,'new_optimizer_steps':0}
    atomic_json(folder/'LATEST_ORIGINAL_COMPLETE_STATE_ACCEPTED.json',result)
    print({k:result[k] for k in ['accepted_latest_complete_original_state','optimizer_steps','hand_gradient_BO3','value_gradient_BO3','missing_generations_completed','uncheckpointed_memory_updates_unrecoverable_and_not_credited','next_training_episode_id']},flush=True)


if __name__=='__main__':main()
