"""Activate one independently authorized stage with immutable scientific inputs."""
import ast
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import shutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr13_scope import AUTH,BASE,TARGET


def ref(path):return {'path':path,'sha256':sha256(ROOT/path)}


def main():
    dest=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030'
    state=read_json(ROOT/'research/autonomy/state.json');policy=read_json(ROOT/'research/autonomy/policy.json')
    if state['active_job'] or state['active_run_id'] or 'TR13' in state.get('forward_phases',{}):
        raise ValueError('Stage activation requires an idle controller and unused phase identity')
    assert sha256(ROOT/AUTH['path'])==AUTH['sha256']
    assert read_json(dest/'transaction-tests.json')['passed']==6
    source='20261028T120947Z_tr12-volume-segment-002-timed_f86562'
    seed=read_json(ROOT/'runs/20261029T033514Z_tr12-early-stop-zero-update-GPU_f6e903/config.json')
    training=read_json(ROOT/'runs/20261029T033514Z_tr12-early-stop-zero-update-GPU_f6e903/remote-training-manifest.json')['training_config']
    training.update(hypothesis_id='TR13',target_decisions=TARGET,decision_milestones=[TARGET],
        primary_change='Additional100000 actual unique successful first-epoch decisions from full TR12-v15; unchanged PPO, legal fixed opponent, seed and precision.',
        success_criteria='Stop at the frozen whole-update endpoint, archive and independently evaluate; no posthoc sample extension or automatic promotion.')
    template='research/autonomy/TR13-training-frozen.json';atomic_json(ROOT/template,training)
    protocol={'schema':1,'hypothesis_id':'TR13','authority':AUTH,'scientific_parent':'TR12 version15',
        'parent_spec':ref('agents/learned/tr12-early-stop-v15/spec.json'),
        'parent_full_recovery':ref('research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json'),
        'scientific_source_run_id':source,'parent_unique':BASE,'additional_unique':100000,'absolute_target':TARGET,
        'inherited_pending':6807,'accounting':'unique_successful_first_epoch_coverage_v1',
        'inherited_pending_coverage_separately_reported':True,'whole_BO3_update_overshoot_reported':True,
        'training':ref(template),'checkpoint_profile':ref('research/autonomy/framework-v2-checkpoint-cadence.json'),
        'evaluation':{'endpoint_selection':'last committed fixed-volume endpoint; no intermediate strength selection',
            'primary':'same frozen legal fixed opponent; endpoint1600 BO3 balanced800/800 vs reused TR12-v15 endpoint1600',
            'development':'same frozen8-opponent panel endpoint100 BO3/opponent balanced50/50 vs reused TR12-v15 panel',
            'reliability_BO3':50,'new_endpoint_BO3_total':2450,'bootstrap_samples':20000,
            'main_threshold_absolute_gain':.05,'main_95CI_lower_required_above':0,
            'native_seed_not_exposed':True,'paired_reproducibility_claimed':False,
            'bootstrap_seed':2026103001,'policy_seed':2026103000,
            'reuse_primary_run':'20261029T041238Z_tr12-early-stop-primary_306458',
            'reuse_development_run':'20261029T051052Z_tr12-early-stop-development_277b56',
            'no_posthoc_sample_extension':True,'training_opponent_overlap_must_be_reported':True,
            'final_pool_promotion_submission':False},
        'hardware':{'GPU_indices':[4,5,6,7],'idle_start':True,'shared_protection':True,'CPU_max':4,'memory_GiB':48},
        'full_data_GitHub_upload':False,'old_TR12_LM02_results_stops_and_all_charges_preserved':True}
    protocol_path='research/autonomy/TR13_PROTOCOL.json';atomic_json(ROOT/protocol_path,protocol)
    config=dict(seed)
    config.pop('TR12_authorization',None)
    config.update(hypothesis_id='TR13_NATIVE_GPU_ACCEPTANCE',budget_hypothesis_id='TR13',forward_phase='TR13',
        TR13_authorization=AUTH,check_variant='tr13_native',training_wall_seconds=5400,
        maximum_attempts=1,engineering_only=True,parent_acceptance_only=True,no_training_updates=True,
        acceptance_identity='TR13_NATIVE_GPU_ACCEPTANCE',training_config_template=template,
        training_config_template_sha256=sha256(ROOT/template),
        framework_v2_checkpoint_cadence=read_json(ROOT/'research/autonomy/framework-v2-checkpoint-cadence.json'),
        primary_change='Only native/GPU full-v15 v2 difference acceptance; no sampling, optimizer step or research credit.',
        success_criteria='Two reliable v2 recovery points; full pending6807 and league/allRNG exact; real complete local ACKs; fresh CUDA restore.')
    config['server_resource_profile']=dict(seed['server_resource_profile'],cpu_quota_cores=4,memory_max_bytes=48*2**30)
    probe=read_json(dest/'readonly-resource-probe.json');apps={x.split(',')[0].strip() for x in probe['compute']}
    choices={int(row.split(',')[0]):[x.strip() for x in row.split(',')] for row in probe['GPU']}
    row=next(choices[i] for i in [7,6,4,5] if int(choices[i][2])<=64 and int(choices[i][5])<=1 and choices[i][1] not in apps)
    config.update(gpu_index=int(row[0]),gpu_uuid=row[1],gpu_preflight_evidence=ref('research/autonomy/activations/TR13-volume-100000-20261030/readonly-resource-probe.json'))
    config_path='research/autonomy/TR13-native-GPU-acceptance.config.json';atomic_json(ROOT/config_path,config)
    normalized=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    atomic_json(ROOT/'research/autonomy/TR13-approved-configurations.json',{'authority':AUTH,'configs':{normalized:{'path':config_path,'role':'engineering','registered_at':utcnow()}}})
    tree=ast.parse((ROOT/'scripts/run_experiment.py').read_text(encoding='utf-8'))
    fun=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='artifact_gib')
    space={'ROOT':ROOT,'Path':Path,'os':os,'stat':stat};exec(compile(ast.Module(body=[fun],type_ignores=[]),'artifact_scan','exec'),space)
    gib=space['artifact_gib']();free=shutil.disk_usage(ROOT).free/2**30
    if gib+10>120 or free<30:raise ValueError('Local stage growth forecast does not fit retained limits')
    state['forward_phases']['TR13']={'authority':AUTH,'status':'preparing','activated_at':utcnow(),
        'protocol':ref(protocol_path),'baseline_budget_used':dict(state['budget_used']),
        'GPU_hours_max':24,'CPU_hours_max':8,'combined_hours_max':32,
        'raw_limits':{'training_run_ids':4,'evaluation_run_ids':3,'engineering_run_ids':6},
        'training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],
        'latest_full_state_source':source,'active_clock_authorization':config['active_clock']['authorization'],
        'native_GPU_acceptance':None,'original_Goal_not_resumed':True,'local_start_artifact_GiB':gib,
        'forecast_additional_local_GiB':10,'initial_GPU_resource_probe':config['gpu_preflight_evidence']}
    state.update(status='authorized_preparing',current_phase='TR13_native_GPU_difference_acceptance',updated_at=utcnow(),
                 next_action='Complete only required native/GPU difference acceptance, then +100000 valid unique decisions and frozen endpoint evaluation.')
    policy['forward_authorizations']['TR13_volume']=AUTH
    policy['execution']['forward_phase_overrides']['TR13']={'authority':AUTH,'GPU_hours':24,'CPU_hours':8,
        'combined_hours':32,'training_job_seconds_max':28800,'evaluation_job_seconds_max':21600,
        'engineering_job_seconds_max':5400,'single_raw_attempts_max':3,'only_registered_phase_jobs':True,
        'one_additional_independently_authorized_volume_experiment':True}
    policy['policy_version']='2026-10-30-v8-TR13-direct-human-100000'
    policy['execution']['framework_v2_checkpoint_cadence']['scientific_training_authorized']=True
    policy['execution']['framework_v2_checkpoint_cadence']['formal_training_driver_integrated']=False
    atomic_json(ROOT/'research/autonomy/policy.json',policy);atomic_json(ROOT/'research/autonomy/state.json',state)
    goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
    with goal.open('a',encoding='utf-8') as stream:
        stream.write('\n\n## 16. 2026-10-30 本线程直接授权的独立 TR13 阶段\n\n用户直接确认：'+read_json(ROOT/AUTH['path'])['answer']+'。仅在独立 TR13 阶段前向生效，不重开或改写 TR12、LM02 的停止、结论、原票据和费用。科学父版为完整 TR12 version15（106935 有效唯一决策、6807 pending），固定终点206935；原PPO、种子、固定合法对手及精度不变。按完整BO3/更新边界停止并如实报告超量，继承pending的覆盖与新采样覆盖分列。先完成必要native/GPU新驱动差异验收，再训练和冻结终点评测；不复跑四组工程性能对照。\n\n范围、输入哈希及2450新终点BO3评测见 `TR13_PROTOCOL.json`；本阶段配置为GPU24/CPU8/合计32作业小时，训练4/评测3/工程6个raw，单训练raw最多8小时净执行、工程差异验收按完整v15载荷最多5400秒，均受项目120/60小时及最终预留保护。等待依原用户授权仅扣除实证共享等待。GPU4–7单卡启动空闲检查、共享保护、原每GPU CPU/内存份额及两端容量硬门禁继续有效。本次使用4CPU/48GiB，不授权共租卡例外。新框架800秒为可靠提交完成间隔，至少60秒提交余量；部分PPO更新必须保存完整参数、优化器、全部RNG、permutation与minibatch游标，不能回到旧父状态重做。\n\n保留至少两个可靠恢复点、完整字节哈希归档及ACK；完整数据仅保留本地和服务器，GitHub上传仍取消。不择优checkpoint、不扩样刷显著性、不窥视最终池、不自动晋级/提交，不新建聊天、子代理、Goal或heartbeat，原Goal仍paused且未完成。授权原文和激活前字节见 `activations/TR13-volume-100000-20261030/`。\n')
    atomic_json(dest/'activation-receipt.json',{'at':utcnow(),'authority':AUTH,'protocol':ref(protocol_path),
        'policy':ref('research/autonomy/policy.json'),'state':ref('research/autonomy/state.json'),
        'local_artifact_GiB':gib,'local_physical_free_GiB':free,'no_job_launched_by_activation':True})
    continuation=read_json(ROOT/'research/autonomy/latest-continuation.json')
    continuation.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=None,
        next_action=state['next_action'],TR13={'authority':AUTH,'protocol':ref(protocol_path),'status':'preparing'})
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
    print(json.dumps({'phase':'TR13','target':TARGET,'local_artifact_GiB':gib,'GPU':config['gpu_index'],'CPU':4,'memory_GiB':48,'next_config':config_path}))

if __name__=='__main__':main()
