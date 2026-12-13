"""Register the shared adapter's original zero state and one fixed BC pass."""
from pathlib import Path
import copy,hashlib,json,random,sys,time
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.framework_v2_training import semantic_digest

FOLDER=ROOT/'research/autonomy/activations/PB2-coverage-20261111'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def rename(value):
    if isinstance(value,dict):return {k.replace('PB1','PB2'):rename(v) for k,v in value.items()}
    if isinstance(value,list):return [rename(v) for v in value]
    return value.replace('PB1','PB2').replace('pb1_','pb2_') if isinstance(value,str) else value

def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    if s.get('active_run_id') or s.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():raise ValueError('Existing original job must end first')
    if ph['arms'].get('OPPONENT_BC'):raise ValueError('An existing opponent origin must not be replaced')
    dataset=read_json(FOLDER/'opponent-data/DATASET.json');completion=read_json(FOLDER/'opponent-data/COMPLETE.json')
    if not completion['complete'] or ref(FOLDER/'opponent-data/DATASET.json')!=completion['dataset']:raise ValueError('Completed frozen dataset differs')
    support=read_json(FOLDER/'SHARED_PUBLIC_SUPPORT.json');bundle=ROOT/support['target_bundle']
    if sha256(bundle/'model.pt')!=support['target_model_sha256']:raise ValueError('Shared migrated parent changed')
    cp=ROOT/'configs/pb2-opponent-bc-science-001.json'
    if cp.exists():raise FileExistsError('Immutable original scientific configuration')
    template=read_json(ROOT/'configs/pb1-main-bc-science-004.json');training=rename(read_json(ROOT/template['training_config_template']))
    c=rename(template)
    for name in ['source_run_id','existing_restore_source','source_v2','local_archive_sources','PB2_input_capsule','PB2_latest_scientific_state_seal']:
        c.pop(name,None)
    settings=dict(epochs=1,actor_learning_rate=3e-5,value_head_learning_rate=1e-4,max_grad_norm=.5,target_nonforced_per_batch=256)
    # Representative teacher-fit diagnostics, frozen before any GPU updates.
    # The rest of the101 validation BO3 remain isolated from training too.
    cohort=read_json(FOLDER/'opponent-data/FROZEN_COHORT.json')
    val=set();covered=set()
    for group in sorted((g for g in cohort['groups'] if g['partition']=='validation'),key=lambda g:hashlib.sha256(('PB2-val/'+g['episode_id']).encode()).hexdigest()):
        archetypes={cohort['per_deck'][d['deck_sha256']]['archetype'] for d in group['seats'].values()}
        if archetypes-covered:val.add(group['episode_id']);covered|=archetypes
    for group in sorted(dataset['validation_groups'],key=lambda g:hashlib.sha256(('PB2-val-fill/'+g['episode_id']).encode()).hexdigest()):
        if len(val)>=16:break
        val.add(group['episode_id'])
    dataref={'path':'inputs/PB2-OPPONENT_BC-full-dataset.json','sha256':completion['dataset']['sha256']}
    training.update(hypothesis_id='PB2',PB2_arm='OPPONENT_BC',bundle_path=support['target_bundle'],parent_model_sha256=support['target_model_sha256'],
        seed=2026111101,bc=settings,supervised_dataset_manifest=dataref,BC_stop_after_training_BO3=dataset['train_complete_BO3'],
        BC_validation_episode_ids=sorted(val),BC_profiled_maximum_batch_seconds=600,
        BC_trainable_parameters='zone_and_GRU_policy_adapter_only')
    protocol_path=ROOT/'research/autonomy/PB2_EXECUTION_PROTOCOL.md'
    protocol_path.write_text('# PB2 coverage and shared-opponent stage\n\nLatest human delegation authorizes prospective budget amendments without repeated confirmation. Preserve old experiments and fees, sole original controller, no new Goal/chat/agent/heartbeat.\n\nFirst stage: one shared public1431-card/1755-attack model, a frozen993 trainingBO3/101 heldBO3 cohort over34 exact lists, one pass. Only the inherited zone/GRU/policy adapter is optimized at3e-5; the migrated Transformer and value-only heads remain byte exact. Full-game GRU BPTT, FP32, actor-visible inputs, all outcomes retained.16 fixed heldBO3 diagnose teacher fit; no claim of teacher/date isolation or game strength.\n\nReuse original full-BC GPU/math/transport/archive evidence. The new public tables have actual CPU gradient and cold-serialization proof; actual full-input CPU/GPU parity runs inline before optimizer updates, followed by genuine scientific checkpoints and normal cold closure. No disposable GPU case per deck.\n\nAfter opponent training, test exact60-card lists in bounded native BO3, distinguish legal coverage from useful challenge, compare own policy/deck candidates on a common development panel, then freeze matched mainBC/C/D, opponents,32768-per-arm measured endpoint and independent stratified evaluation before main science. Original500 test IDs remain unopened until final models sealed.\n\nRetain the original one-GPU4–7 sharing limits,4CPU/48GiB ceiling,800s two-point reliable recovery, owned HDD2 root and20GiB physical reserve. Initial PB2 envelope48GPUh/24CPUh/train12/engineering4/eval12/data24; amend from actual remaining need under direct authority, without clearing old costs/counts.\n',encoding='utf-8')
    scientific=FOLDER/'OPPONENT_SCIENCE_PROTOCOL.json'
    atomic_json(scientific,{'at':utcnow(),'stage':'PB2 shared opponent construction only','dataset':completion['dataset'],'source_cohort':completion['frozen_cohort'],
        'BC_settings':{'OPPONENT_BC':settings,'BC':None},'BC_seeds':{'OPPONENT_BC':training['seed']},
        'BC_stop_points':{'OPPONENT_BC':[dataset['train_complete_BO3']],'BC':[]},
        'BC_validation_episode_ids':{'OPPONENT_BC':training['BC_validation_episode_ids']},
        'supervised_dataset_manifests':{'OPPONENT_BC':dataref},'BC_trainable_parameters':training['BC_trainable_parameters'],
        'full_game_GRU_BPTT_no_truncation':True,'maximum_source_actor_game_nonforced':dataset['maximum_complete_actor_game_nonforced'],
        'PPO_effective_unique_decisions_per_arm':32768,'PPO_seed':2026111102,'ppo':training['ppo'],'evaluation_cases':[],
        'main_C_D_not_yet_admitted_or_frozen':True,'offline500_unopened':True,'teacher_fit_is_not_win_rate':True})
    atomic_json(FOLDER/'OPPONENT_TRAINING_TEMPLATE.json',training)
    from ptcg_lab.tr17_rl_core import load_full_actor,optimizer_for,evaluate_sequences
    from ptcg_lab.pb2_adapter import configure
    torch.set_num_threads(2);model,features,_=load_full_actor(bundle,support['target_model_sha256'],reset_value=False,model_extensions=training['model_extensions'])
    configure(model,training);model.eval()
    # One actual complete source game checks adapter gradients; no CPU step is
    # performed and the original scientific model remains unchanged.
    game=min((x for g in dataset['train_groups'] for x in g['games']),key=lambda x:x['metadata']['nonforced'])
    source_by_sha={x['sha256']:x for x in read_json(FOLDER/'opponent-data/SOURCES.json')}
    from ptcg_lab.pb1_bc_data import load_teacher_game
    r=game['arrays'];decisions=load_teacher_game(ROOT/source_by_sha[r['sha256']]['local_path'],game['metadata'],learner_revision=0,expected_sha256=r['sha256'],expected_logical_sha256=r['logical_array_sha256'])
    loss=-evaluate_sequences(model,decisions,features.b.STOP)[0].mean();loss.backward()
    gradients={prefix:any(p.grad is not None and torch.count_nonzero(p.grad)>0 for n,p in model.named_parameters() if n.startswith(prefix)) for prefix in ['memory.','zone_attention.','policy_residual.']}
    if not all(gradients.values()) or any(p.grad is not None for n,p in model.named_parameters() if n.startswith('base.')):
        raise ValueError('Full-game shared adapter gradient mask differs')
    model.zero_grad(set_to_none=True)
    random.seed(training['seed']);np.random.seed(training['seed']);torch.manual_seed(training['seed'])
    optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
    rng={'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state().clone(),'cuda':[]}
    value={'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng,'cpu_sampler_rng':rng['torch'].clone(),
        'version':0,'model_state_revision':0,'trained_decisions':0,'unique_PPO_trained_decisions':0,'next_series_id':0,'updates':[],
        'partial_ppo':None,'inherited_pending_remaining':0,'PB2_role':'OPPONENT_BC','PB2_arm':'OPPONENT_BC',
        'decision_namespace':'PB2-OPPONENT_BC-original-science-origin','model_extensions':training['model_extensions'],'model_schema':model.metadata(),
        'parent_lineage_effective_unique':939244,'parent_lineage_model_revision':657,'PB2_public_support_migration':ref(FOLDER/'SHARED_PUBLIC_SUPPORT.json'),
        'original_parent_Adam_preserved_in_archive_not_used_by_new_stage':True,
        'optimizer_initialization':'fresh_Adam_for_BC_and_fresh_equal_Adam_at_each_PPO_arm_start',
        'GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start':True,'new_sampling_seed':training['seed'],'PPO_effective_unique_credit_from_BC':0}
    fork=FOLDER/'ORIGINAL_OPPONENT_BC_ZERO.pt';atomic_torch_save(fork,value,replace=False)
    restored=torch.load(fork,map_location='cpu',weights_only=False)
    if semantic_digest(value)!=semantic_digest(restored) or restored['optimizer']['state']:raise ValueError('Original zero model/Adam/RNG cold restore differs')
    forkref={**ref(fork),'bytes':fork.stat().st_size,'complete_state_semantic_sha256':semantic_digest(value),'actor_value_semantic_sha256':semantic_digest(value['model']),'new_optimizer_states':0}
    source_map=FOLDER/'OPPONENT_INPUT_SOURCES.json';atomic_json(source_map,{'files':list(source_by_sha.values())})
    from ptcg_lab.pb1_data_contract import deck_digest
    own=deck_digest(list(map(int,(bundle/'deck.csv').read_text().split())))
    inputs=FOLDER/'FROZEN_OPPONENT_INPUTS.json';atomic_json(inputs,{'at':utcnow(),'own_deck_bindings':{'OPPONENT_BC':own},'dataset':completion['dataset'],'public_support':ref(FOLDER/'SHARED_PUBLIC_SUPPORT.json'),'original_CPU_origin':forkref,'offline500_unopened':True})
    from ptcg_lab.pb2_scope import AUTH
    from ptcg_lab.pb2_transport import SPEC as transport
    from ptcg_lab.pb2_clock_health import SPEC as health
    c.update(project_path=str(ROOT),forward_phase='PB2',hypothesis_id='PB2',budget_hypothesis_id='PB2',check_variant='pb2_native',
        PB2_role='OPPONENT_BC',PB2_arm='OPPONENT_BC',PB2_learning_role='OPPONENT_BC',PB2_authorization=AUTH,PB2_protocol=ref(protocol_path),
        PB2_science_protocol=ref(scientific),training_config_template=(FOLDER/'OPPONENT_TRAINING_TEMPLATE.json').relative_to(ROOT).as_posix(),
        training_config_template_sha256=sha256(FOLDER/'OPPONENT_TRAINING_TEMPLATE.json'),PB2_fork_input=forkref,
        PB2_frozen_input_manifest=ref(inputs),PB2_supervised_dataset_local=completion['dataset'],PB2_supervised_source_map=ref(source_map),
        PB2_transport_reconnect=transport,active_clock_health_publication=health,PB2_total_new_server_growth_ceiling_bytes=32*2**30,
        reserved_future_bytes=2*2**30,training_wall_seconds=21540,
        primary_change='One shared zone/GRU policy adapter over34 exact public decks; expanded public-card support; inherited Transformer frozen',
        success_criteria='Complete fixed one-pass actor-only993BO3 adaptation with genuine adapter updates/fullGRU BPTT and complete latest recovery; then assess actual native strength per exact list',
        inline_archive_postflight=True)
    # Preserve hardware, storage ownership and the original hard resource
    # protections. Only the new stage's own data-growth cap differs.
    ph.update(protocol=ref(protocol_path),frozen_science_protocol=ref(scientific),supervised_training_admitted=True,
        opponent_training_admitted=True,scientific_training_admitted=False,current_runtime_candidate=None,
        active_clock_authorization=template['active_clock']['authorization'],
        server_preparation_constraints={'prospective_new_server_growth_GiB_max':32},
        role_run_ids={'OPPONENT_BC':[],'BC':[],'C':[],'D':[],'engineering':[],'evaluation':[]})
    ph['arms']['OPPONENT_BC']={'initial_CPU_origin':forkref,'positive_optimizer_state_exists':False,'training_finished':False}
    from ptcg_lab.pb2_server import trial_source_files
    from ptcg_lab.pb2_framework import SWITCHES
    sources=trial_source_files(ROOT,ROOT,c);runtime=FOLDER/'PB2-runtime-candidate-001.json'
    atomic_json(runtime,{'at':utcnow(),'authority':AUTH,'optimizations':SWITCHES,'runtime_sources':{n:hashlib.sha256(b).hexdigest() for n,b in sources.items()},
        'new_public_tables_and_adapter_scope':ref(FOLDER/'SHARED_PUBLIC_SUPPORT.json'),'original_numerical_algorithms_unchanged':True})
    c['framework_v3_manifest']=ref(runtime);ph['current_runtime_candidate']=ref(runtime)
    proof=FOLDER/'OPPONENT_COMMON_FORWARD_REUSE.json'
    atomic_json(proof,{'at':utcnow(),'complete':True,'scientific_decision_credit':0,'accepted_learning_roles':['OPPONENT_BC'],
        'framework_v3_manifest_sha256':sha256(runtime),'changed_public_support_CPU_gradient_and_cold_verified':True,
        'inherited_GPU_BC_full_game_optimizer_and_cold_evidence_reused':True,
        'changed_input_full_CPU_GPU_parity_enforced_before_first_optimizer':True,'all_positive_states_latest_only_with_two_recovery_points':True,
        'CPU_support':ref(FOLDER/'SHARED_PUBLIC_SUPPORT.json'),'actual_complete_source_game_gradient_probe':{'episode':game['metadata']['group_id'],'seat':game['metadata']['seat'],'round':game['metadata']['round'],'decisions':len(decisions),'gradients':gradients,'optimizer_steps':0},
        'original_full_BC_GPU_evidence':s['forward_phases']['PB1']['supervised_difference_acceptance'],
        'new_runtime_GPU_optimizer_and_cold_evidence':'PENDING_INLINE_ACTUAL_SCIENTIFIC_RUN; not claimed completed in this forward reuse receipt',
        'not_an_engineering_checkpoint_or_new_native_strength_claim':True})
    c['PB2_acceptance_bundle']=ref(proof);ph['supervised_difference_acceptance']=ref(proof)
    atomic_json(cp,c)
    digest=hashlib.sha256(json.dumps(c,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry=ROOT/'research/autonomy/PB2-approved-configurations.json';atomic_json(registry,{'authority':AUTH,'configs':{digest:{**ref(cp),'role':'OPPONENT_BC','original_zero_only':True}}})
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_stage(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,True,False)
    validate_shared_server_job(ROOT,c,s)
    # Reconcile the bounded read-only query and local preparation once.
    prior=FOLDER/'SERVER_CAPACITY_READONLY_001.json';cost=time.monotonic()-began+read_json(prior)['CPU_seconds']+60
    fee=FOLDER/'OPPONENT_PREPARATION_CPU.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'GPU_seconds':0,'new_raw':0,'includes_capacity_read':ref(prior),'conservative_code_and_protocol_preparation_allowance_seconds':60})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee))
    ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['last_prepared_config']=ref(cp);ph['next_action']='Launch original PB2 shared opponent adapter BC; inline first-input GPU parity then genuine science, no disposable acceptance raw.'
    s.update(updated_at=utcnow(),current_phase='PB2_SHARED_OPPONENT_BC_READY',last_completed_action='Shared opponent source/model/protocol frozen; old evidence reused and new GPU parity inline',next_action=ph['next_action'])
    atomic_json(sp,s);lpath=ROOT/'research/autonomy/latest-continuation.json';l=read_json(lpath);l.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],current_phase=s['current_phase'],next_action=ph['next_action']);atomic_json(lpath,l)
    print({'config':ref(cp),'train_BO3':dataset['train_complete_BO3'],'train_nonforced':dataset['train_nonforced_decisions'],'validation_diagnostic_BO3':len(val),'runtime_sources':len(sources),'trainable_parameters':sum(p.numel() for p in model.parameters() if p.requires_grad),'total_parameters':sum(p.numel() for p in model.parameters()),'new_engineering_raw':0})

if __name__=='__main__':main()
