"""Transfer the already completed BC through the frozen public-table expansion.

This is CPU model preparation: it executes no optimizer and credits no PPO.
"""
from pathlib import Path
import copy,json,os,random,shutil,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.framework_v2_training import semantic_digest


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert job.resolve()==job and os.getuid()==1005
    assert sys.prefix==p['project_root']+'/.venv' and os.environ['CUDA_VISIBLE_DEVICES']==''
    torch.set_num_threads(1)
    support=read_json(ROOT/p['support']['path']);assert sha256(ROOT/p['support']['path'])==p['support']['sha256']
    assert support['source_model_sha256']==p['common_original_parent_sha256']
    bundle=ROOT/support['target_bundle'];assert sha256(bundle/'model.pt')==support['target_model_sha256']
    from ptcg_lab.tr16_source import read_full
    source=p['old_completed_BC'];value,point,_=read_full(Path(p['project_root'])/'jobs'/source['run_id'],source['run_id'],source['lease_epoch'],source['index_sha256'])
    assert point==source['point'] and value['state_semantic_sha256']==source['full_state_semantic_sha256']
    assert value['model_state_revision']==830 and value['supervised_state']['finished']
    assert value['supervised_state']['complete_training_BO3']==960 and value['supervised_state']['nonforced_exposures']==257417
    old=value['model'];scaffold=torch.load(bundle/'model.pt',map_location='cpu',weights_only=True);new=copy.deepcopy(scaffold);grown=set()
    buffers={'base.'+k for k in ['card_static','card_attacks','card_skills','att_static','card_text','att_text','skill_text']}
    assert old.keys()==scaffold.keys()
    for key,tensor in old.items():
        if key in buffers:continue
        if tensor.shape==new[key].shape:new[key]=tensor.clone()
        else:
            assert tensor.ndim==new[key].ndim and tensor.shape[1:]==new[key].shape[1:] and tensor.shape[0]<=new[key].shape[0],key
            new[key][:tensor.shape[0]]=tensor;grown.add(key)
    legacy_skills=0;skills={}
    for card in read_json(ROOT/'ptcg_lab/public_cg/metadata.json')['cards']:
        for skill in card['skills'][:2]:skills.setdefault((skill['name'],skill['text']),len(skills)+1)
        if card['cardId']==1267:legacy_skills=len(skills)
    limits={'base.card_id_emb.weight':1268,'base.attack_id_emb.weight':1557,'base.skill_id_emb.weight':legacy_skills+1}
    for key,kind in [('base.card_id_emb.weight','cards'),('base.attack_id_emb.weight','attacks'),('base.skill_id_emb.weight','skills')]:
        for index,parents in support['initialization_mapping'][kind].items():new[key][int(index)]=old[key][parents].mean(0)
    for key,tensor in old.items():
        if key in buffers:assert torch.equal(new[key],scaffold[key])
        elif key in limits:assert torch.equal(new[key][:limits[key]],tensor[:limits[key]])
        elif key in grown:assert torch.equal(new[key][:tensor.shape[0]],tensor) and torch.equal(new[key][tensor.shape[0]:],scaffold[key][tensor.shape[0]:]),key
        else:assert torch.equal(new[key],tensor),key
    folder=ROOT/p['artifact_folder'];folder.mkdir(parents=True,exist_ok=False)
    target=ROOT/p['BC_bundle'];target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(bundle,target,copy_function=os.link,ignore=shutil.ignore_patterns('model.pt','spec.json','__pycache__','*.pyc'))
    torch.save(new,target/'model.pt');restored=torch.load(target/'model.pt',map_location='cpu',weights_only=True)
    assert semantic_digest(restored)==semantic_digest(new)
    spec=read_json(bundle/'spec.json');spec.update(id=target.name,path=target.relative_to(ROOT).as_posix(),model_sha256=sha256(target/'model.pt'),PB2_inherited_completed_BC=source,PB2_new_supervised_updates=0)
    atomic_json(target/'spec.json',spec)
    from ptcg_lab.tr17_rl_core import load_full_actor,optimizer_for
    outputs={}
    for role,actor in [('C',bundle),('D',target)]:
        model,_,_=load_full_actor(actor,sha256(actor/'model.pt'),reset_value=False,model_extensions=p['model_extensions'])
        seed=p['PPO_seed'];random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
        optimizer=optimizer_for(model,p['ppo']['actor_learning_rate'],p['ppo']['value_head_learning_rate']);assert not optimizer.state_dict()['state']
        rng={'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state().clone(),'cuda':[]}
        origin={'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng,'cpu_sampler_rng':rng['torch'].clone(),
                'version':0,'model_state_revision':0,'trained_decisions':0,'unique_PPO_trained_decisions':0,'next_series_id':0,'updates':[],
                'partial_ppo':None,'inherited_pending_remaining':0,'PB2_role':role,'PB2_arm':role,'decision_namespace':'PB2-'+role+'-original-science-origin',
                'model_extensions':p['model_extensions'],'model_schema':model.metadata(),'parent_lineage_effective_unique':939244,'parent_lineage_model_revision':657,
                'original_parent_Adam_preserved_in_archive_not_used_by_new_stage':True,'optimizer_initialization':'fresh_Adam_for_BC_and_fresh_equal_Adam_at_each_PPO_arm_start',
                'GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start':True,'new_sampling_seed':seed,'PPO_effective_unique_credit_from_BC':0,
                'PB2_public_support_migration':p['support'],'inherited_completed_BC':source if role=='D' else None}
        path=folder/('ORIGINAL_'+role+'_ZERO.pt');atomic_torch_save(path,origin,replace=False)
        assert semantic_digest(torch.load(path,map_location='cpu',weights_only=False))==semantic_digest(origin)
        outputs[role]={'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path),'bytes':path.stat().st_size,
                       'complete_state_semantic_sha256':semantic_digest(origin),'actor_value_semantic_sha256':semantic_digest(origin['model']),'new_optimizer_states':0}
        del model,optimizer,origin
    report={'at':utcnow(),'complete':True,'old_completed_BC':source,'inherited_BO3':960,'inherited_nonforced':257417,'inherited_BC_optimizer_steps':830,
            'new_BC_optimizer_steps':0,'new_PPO_effective_unique':0,'all_nonexpanded_nonbuffer_old_BC_actor_tensors_exact':True,'expanded_auxiliary_heads_old_rows_exact':True,'trained_real_legacy_embedding_rows_exact':True,'expanded_parameter_names':sorted(grown),
            'same_original_public_support_initialization_mapping':p['support'],'new_padding_from_same_frozen_scaffold':True,
            'inherited_trunk_tensors_changed_by_original_BC':sum(not torch.equal(tensor[:limits[key]],scaffold[key][:limits[key]]) if key in limits else not torch.equal(tensor,scaffold[key][:tensor.shape[0]] if key in grown else scaffold[key]) for key,tensor in old.items() if key.startswith('base.') and key not in buffers),
            'obsolete_reserved_UNK_rows_now_public_are_replaced_by_the_same_frozen_expansion_mapping':True,'full_original_BC_model_including_old_reserved_rows_retained_in_original_archive':True,
            'capacity_equal_C_D':True,'fresh_equal_PPO_Adam_seed':p['PPO_seed'],'cold_serialization_exact':True,'outputs':outputs,
            'BC_bundle':p['BC_bundle'],'BC_model_sha256':sha256(target/'model.pt'),'BC_training_in_expanded_schema_claimed':False,
            'not_a_GPU_native_PPO_acceptance_or_new_training_result':True}
    atomic_json(folder/'INHERITED_BC_TRANSFER.json',report);atomic_json(job/'metrics.json',report)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in [*folder.rglob('*'),target/'model.pt',target/'spec.json']:
            if f.is_file():z.write(f,f.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
