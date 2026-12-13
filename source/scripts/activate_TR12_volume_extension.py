"""One prospective, owner-controlled TR12 activation; preserve all old bytes."""
import copy
import os
import time
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation,activation_protected_hashes

AUTH='research/autonomy/authorizations/post-TR11-320768-completion-budget-20261028.json'
AUTH_SHA='971709f6510a8c83527dd42175a9459e12861c00544f489067765dc6d2412ff4'
PARENT='20261027T160313Z_tr11-authorized-second-posix-fixed_1eae55'


def ref(path):
    path=Path(path);return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    started=time.perf_counter()
    assert sha256(ROOT/AUTH)==AUTH_SHA
    authority=read_json(ROOT/AUTH);auth={'path':AUTH,'sha256':AUTH_SHA}
    sp=ROOT/'research/autonomy/state.json';pp=ROOT/'research/autonomy/policy.json'
    state=read_json(sp);policy=read_json(pp);stage=state['research_stage']
    assert state['controller_thread_id']==authority['authorized_execution_controller_thread_id']
    assert not state.get('active_job') and not state.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_activation(ROOT,policy,state);validate_no_unreconciled_remote(ROOT,state)
    assert 'TR12' not in stage['hypotheses'] and stage['hypotheses']['TR11']['status']=='completed'
    assert state['goal_status']=='paused' and state['budget_used']['executed_research_experiments']==35
    assert stage['diagnostic_hypotheses_started']==stage['diagnostic_hypotheses_completed']==2
    differences=[p for p,h in authority['source_snapshots_sha256'].items() if sha256(ROOT/p)!=h]
    assert not differences, 'Reconcile changed current evidence before activating: '+repr(differences)
    tm=read_json(ROOT/'runs'/PARENT/'metrics.json')
    milestone=read_json(ROOT/'runs'/PARENT/'remote-results/milestones/49166/manifest.json')
    assert tm['complete'] and tm['unique_PPO_trained_decisions']==49173
    assert milestone['full_state']['checkpoint']['sha256']==authority['experiment']['parent_full_checkpoint_sha256']
    assert not milestone['pending']
    old=copy.deepcopy(state);old_policy=copy.deepcopy(policy)
    previous=stage['activation_receipt'];previous_hash=sha256(ROOT/previous)
    folder=ROOT/'research/autonomy/activations/TR12-volume-320768-20261028'
    assert not folder.exists();folder.mkdir()
    originals=['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/CURRENT_GOAL.md',
        'research/autonomy/latest-continuation.json','research/autonomy/current-goal-revision.json','AGENTS.md',
        'research/autonomy/CURRENT_VOLUME.json','research/autonomy/preregistrations/TR11.json']
    before={}
    for index,name in enumerate(originals):
        source=ROOT/name;dest=folder/f'{index}-{source.name}'
        with dest.open('xb') as stream:stream.write(source.read_bytes());stream.flush();os.fsync(stream.fileno())
        before[name]=ref(dest)
    old_results={p.relative_to(ROOT).as_posix():sha256(p) for p in (ROOT/'research/autonomy').glob('TR*-result.json')}
    receipt_path=folder/'receipt.json'
    receipt={'at':utcnow(),'status':'prepared','cycle_id':stage['cycle_id'],'authority':auth,
        'parent_activation_receipt':previous,'parent_activation_receipt_sha256':previous_hash,
        'preserved_before':before,'old_scientific_results_sha256':old_results,
        'source_snapshot_changes':differences,'original_platform_Goal_untouched':True}
    atomic_json(receipt_path,receipt)

    base=read_json(ROOT/'configs/training/tr11_continuous_basic_learning.json')
    training=copy.deepcopy(base)
    training.update(hypothesis_id='TR12',target_decisions=369941,decision_milestones=[369941],
        primary_change='Only additional320768 actual unique PPO decisions from complete TR11 state; same optimizer, seed, reward and frozen legal opponent.',
        success_criteria='Complete the fixed actual-decision endpoint and all preregistered independent BO3 evaluations; report positive, negative or inconclusive results without sample extension.')
    training_path=ROOT/'configs/training/tr12_volume_320768.json';assert not training_path.exists();atomic_json(training_path,training)
    panel=read_json(ROOT/'research/opponents/development_TR10_eight.json')
    assert len(panel['opponents'])==8 and panel['combined_weights']==[.125]*8
    assert len({o['archetype'] for o in panel['opponents']})>=4 and len({o['lineage'] for o in panel['opponents']})>=3
    baseline=read_json(ROOT/'agents/learned/tr11-fixed-opponent/spec.json')
    anchor_manifest=read_json(ROOT/'research/opponents/release_anchor.json');anchor=anchor_manifest['spec']
    assert baseline['model_sha256']==tm['model_sha256']==sha256(ROOT/baseline['path']/'model.pt')
    opponents=copy.deepcopy(panel['opponents']);asset_hashes={}
    for spec in [*opponents,baseline,anchor]:
        directory=ROOT/spec['path']
        for path in directory.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc':asset_hashes[path.relative_to(ROOT).as_posix()]=sha256(path)
        for name,digest in spec.get('files',{}).items():assert sha256(directory/name.replace('\\','/'))==digest
        if spec.get('model_sha256'):assert sha256(directory/'model.pt')==spec['model_sha256']
    assert all(asset_hashes[(ROOT/anchor['path']/n.replace('\\','/')).relative_to(ROOT).as_posix()]==h for n,h in anchor_manifest['files'].items())
    opponent_path=ROOT/'research/opponents/development_TR12_frozen.json'
    atomic_json(opponent_path,{'at':utcnow(),'role':'development_only','opponents':opponents,'weights':[.125]*8,
        'original_four_weights':[.25]*4,'training_overlap':['ppo','shared_ppo_lineage_variants'],
        'eight_distinct_algorithms_claimed':False,'asset_sha256':asset_hashes,'source':ref(ROOT/'research/opponents/development_TR10_eight.json')})
    endpoint={'bind':'completed_TR12_endpoint_model_spec'}
    common={'project_path':str(ROOT),'job_kind':'evaluation','hypothesis_id':'TR12','forward_phase':'TR12',
        'TR12_authorization':auth,'workers':8,'maximum_attempts':3,'save_all_replays':True,'stop_on_internal_fallback':True,
        'bootstrap_samples':20000,'native_environment_seed_not_exposed':True,'no_posthoc_extension':True,
        'endpoint_selection':'First committed whole-BO3/minibatch endpoint at or above369941 actual unique decisions; no intermediate model selection.'}
    fixed=copy.deepcopy(base['league']['fixed_opponents'][0])
    primary={**common,'evaluation_stage':'TR12_primary_fixed_opponent','series_count':3200,'policy_seed':2026102800,
        'bootstrap_seed':2026102801,'matchups':[{'cell_id':name+'-vs-ppo','series_count':1600,'candidate':spec,'reference':fixed}
            for name,spec in [('TR11',baseline),('endpoint',endpoint)]],
        'learning_gate':{'point_gain_min':.05,'ci95_lower_strictly_above':0},'balanced_seats_per_arm':[800,800]}
    secondary={**common,'evaluation_stage':'TR12_secondary_development','series_count':2400,'policy_seed':2026202800,
        'bootstrap_seed':2026102802,'opponent_manifest':ref(opponent_path),'matchups':[
            {'cell_id':name+'-vs-'+opponent['id'],'series_count':100,'candidate':spec,'reference':opponent}
            for opponent in opponents for name,spec in [('endpoint',endpoint),('TR11',baseline),('anchor',anchor)]],
        'balanced_seats_per_cell':[50,50],'weights':[.125]*8,
        'reported_contrasts':['endpoint-minus-TR11','endpoint-minus-anchor','TR11-minus-anchor'],
        'original_four_subpanel_also_reported':True,'secondary_claims_descriptive_without_multiplicity_adjustment':True,
        'promotion_requires_all_existing_independent_gates':True}
    primary_path=ROOT/'configs/evaluation/tr12_primary_template.json';secondary_path=ROOT/'configs/evaluation/tr12_development_template.json'
    atomic_json(primary_path,primary);atomic_json(secondary_path,secondary)
    protocol={'at':utcnow(),'hypothesis_id':'TR12','authority':auth,'parent_run_id':PARENT,
        'parent_full_state':milestone,'parent_actual_unique_decisions':49173,'parent_PPO_updates':8,
        'additional_actual_unique_decisions':320768,'absolute_unique_endpoint':369941,
        'training':ref(training_path),'primary_evaluation':ref(primary_path),'secondary_evaluation':ref(secondary_path),
        'fixed_parent_spec':ref(ROOT/'agents/learned/tr11-fixed-opponent/spec.json'),
        'release_anchor':ref(ROOT/'research/opponents/release_anchor.json'),'opponent_manifest':ref(opponent_path),
        'smoke':{'series_count':50,'candidate':'completed_TR12_endpoint','reference':fixed,'seats':[25,25],'policy_seed':2026302800,
            'purpose':'Reliability only; no score-based selection'},
        'limits':authority['resolved_forward_limits'],'retry_contract':authority['execution_and_retry_contract'],
        'same_scientific_settings_except_training_volume':True,'all_prior_results_attempts_and_costs_retained':True,
        'final_holdout_access_authorized':False,'no_intermediate_endpoint_selection':True,'no_automatic_promotion':True,
        'source_hash_binding_required_before_first_training':True,'route_acceptance_required_before_training':True}
    protocol_path=folder/'TR12_PROTOCOL.json';atomic_json(protocol_path,protocol)
    prereg_path=ROOT/'research/autonomy/preregistrations/TR12.json'
    atomic_json(prereg_path,{'at':utcnow(),'hypothesis_id':'TR12','research':True,'final':False,'diagnostic':True,
        'max_raw_runs':20,'training_raw_runs_max':16,'evaluation_raw_runs_max':4,'maximum_attempts':3,
        'combined_compute_hours_max':96,'protocol':ref(protocol_path),'config_hashes':[],
        'scientific_training_config':ref(training_path),'evaluation_templates':[ref(primary_path),ref(secondary_path)],
        'source_and_runtime_bindings_pending':True,'closed_TR11_not_reopened':True})

    policy['policy_version']='2026-10-28-v3-TR12-volume-completion-forward'
    policy['budget'].update(gpu_job_wall_hours_max=120,executed_research_experiments_max=64,new_workspace_artifacts_gib_max=120,
        new_workspace_artifacts_warning_gib=100)
    policy['stopping'].update(new_raw_research_runs_max=54,new_raw_research_runs_regular_max=48,
        additional_diagnostic_hypotheses_max_total=3,
        latest_forward_raw_allowance={'authority':auth,'global':64,'new_stage':54,'regular':48,'reserved_final':6})
    hybrid=policy['execution']['hybrid'] if 'hybrid' in policy['execution'] else None
    if hybrid is None:
        matches=[v for v in policy['execution'].values() if isinstance(v,dict) and 'canonical_project_root' in v]
        assert len(matches)==1;hybrid=matches[0]
    for key in list(hybrid):
        if key in ('server_workspace_gib_max','server_workspace_hard_gib_max','server_workspace_hard_max_gib'):hybrid[key]=80
    hybrid['server_workspace_warning_gib']=64
    hybrid['server_workspace_target_gib']=64
    hybrid['TR12_storage_scope']={'hard_GiB':80,'warning_GiB':64,'authority':auth,'remote_profile_difference_acceptance_required':True}
    policy.setdefault('forward_authorizations',{})['TR12_volume']=auth
    policy['execution']['forward_phase_overrides']={'TR12':{'authority':auth,'GPU_hours':84,'CPU_hours':12,
        'combined_hours':96,'training_job_seconds_max':28800,'evaluation_job_seconds_max':21600,
        'engineering_job_seconds_max':1800,'single_raw_attempts_max':3,'only_registered_phase_jobs':True}}
    atomic_json(pp,policy)
    stage['activation_receipt']=receipt_path.relative_to(ROOT).as_posix()
    stage['hypotheses']['TR12']={'status':'registered','diagnostic':True,'run_ids':[],
        'preregistration_path':prereg_path.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(prereg_path)}
    state['forward_phases']={'TR12':{'status':'preparing','authority':auth,'activated_at':utcnow(),
        'baseline_budget_used':copy.deepcopy(old['budget_used']),'research_raw_max':20,'training_raw_max':16,'evaluation_raw_max':4,
        'GPU_hours_max':84,'CPU_hours_max':12,'combined_hours_max':96,'startup_repair_seconds_used':0,
        'training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],'protocol':ref(protocol_path)}}
    state.setdefault('historical_stop_boundaries',[]).append({'at':utcnow(),'previous_blocker':copy.deepcopy(state.get('blocker')),
        'superseded_for_only_one_new_TR12_hypothesis_by':auth})
    state['blocker']=None
    state.update(updated_at=utcnow(),status='ready',current_phase='TR12_AUTHORIZED_ROUTE_PREPARATION',
        next_action='Implement and verify the scoped TR12 runtime/storage/full-state segmented continuation route, then execute the frozen320768decision endpoint and5650BO3 acceptance within all phase caps.')
    note='''
## 11. 2026-10-28 前向授权：TR12 训练量实验

本节及有效 policy 对新的 TR12 优先于第1–10节中的旧限额/旧运行快照；旧 run、票据、deadline、费用、attempt 和科学结论原样保留。授权见 `authorizations/post-TR11-320768-completion-budget-20261028.json`，激活和原字节备份见 `activations/TR12-volume-320768-20261028/receipt.json`。数值是执行该次用户完成实验授权的有界配置。

TR11 已完成且 inconclusive。仅新增 TR12 一个诊断：从 TR11 完整终点49173实际决策/8更新继承 actor、critic、optimizer、全部RNG、league/cursor/pending，新增320768真实唯一且首epoch成功优化覆盖的决策，固定绝对终点369941。整BO3/minibatch越过目标须如实记录。唯一科学变量为进一步训练量，继承TR11固定合法对手和全部PPO设置；中间checkpoint仅用于健康和恢复，不择优评测。

新阶段GPU累计84作业小时、CPU累计12作业小时、合计96小时，准备/恢复/归档/评测均入账。项目累计GPU120小时、CPU60小时；最终8GPU/12CPU小时继续保护。新训练raw每个最多8小时，评测每个最多6小时；原绝对deadline不延长，终态身份核验后再签下一段。新阶段研究raw最多20，其中训练16/评测4；单raw至多3attempt，零更新启动至多2修复重试、每raw排障1800秒、阶段累计10800秒，均计入上述时间。每工程验收作业最多1800秒。任何正更新后只能完整状态续训，不能从原父状态重开。项目raw64，原阶段新增54/普通48；最终6raw保护，旧计数不清零。诊断总上限只增至3，12假设总上限不变，余量不授权其他假设。

本地项目工作集120GiB硬上限/100GiB预警，服务器项目总工作集80GiB硬上限/64GiB预警，含HDD1旧只读副本；两端物理空闲至少20GiB。唯一服务器可写根仍为HDD2原专属目录；新存储上限必须经所有权/真实路径/挂载/容量差异核验和运行门禁接入后才可用于启动。单张启动时空闲的授权GPU4–7，优先6/7，无独占预留，继续共享保护。初始3CPU/32GiB，各自不超过实时每GPU原授权份额。禁止影响他人、sudo或系统/共享环境改动。

训练前冻结协议：相同固定对手的TR11父版/终点各1600完整BO3、各800/800席位；8对手开发面板终点/TR11/release_anchor每对手每策略100BO3、各50/50席位；另50BO3可靠性初检。共5650BO3。固定种子、对手权重和全部输入哈希见TR12_PROTOCOL及评测模板。主门槛仍为增益至少0.05且95%CI下界>0，20000次完整BO3 bootstrap。native环境未暴露seed，不宣称配对复现。完整报告所有结果及训练对手重叠限制，不追加样本刷显著性，不窥视最终池；晋级/提交仍需原全部独立门槛。

复用输入未变的完整归档和恢复证据；只对新父模型数值、分段恢复、票据/硬时限/存储门禁做必要差异验收。保留两个可靠恢复点、600秒最长checkpoint间隔、完整ACK后且无恢复引用才释放原件。唯一控制器仍为当前聊天；不新建聊天、子代理、第二Goal或默认heartbeat，不恢复或完成原paused Goal。当前真实进度只读state/latest-continuation及真实run证据。
'''
    gp=ROOT/'research/autonomy/CURRENT_GOAL.md';gp.write_text(gp.read_text(encoding='utf-8')+'\n'+note,encoding='utf-8')
    ag=ROOT/'AGENTS.md';old_agents=ag.read_text(encoding='utf-8');suffix=old_agents[old_agents.index('# PTCG 项目执行约定'):]
    ag.write_text('# 当前执行入口（2026-10-28 TR12 前向授权）\n\n完整当前目标唯一正文为 `research/autonomy/CURRENT_GOAL.md`，最新边界为第11节。先读有效policy/state/latest-continuation和相关真实报告。原字节见激活收据，不再叠加旧入口中的运行快照。\n'+note+'\n'+suffix,encoding='utf-8')
    revision={'at':utcnow(),'revision':'TR12-volume-320768-forward-20261028','current_goal':ref(gp),
        'receipt':receipt_path.relative_to(ROOT).as_posix(),'previous_revision':before['research/autonomy/current-goal-revision.json'],
        'goal_id':state['goal_id'],'observed_platform_status':'paused','platform_body_updated':False,'platform_status_mutated':False,
        'new_goal_or_controller_created':False,'to_thread_id':state['controller_thread_id'],'policy_current_sha256':sha256(pp)}
    atomic_json(ROOT/'research/autonomy/current-goal-revision.json',revision)
    assert state['budget_used']==old['budget_used']
    assert all(stage[k]==old['research_stage'][k] for k in ['regular_raw_runs','final_raw_runs','completed_valid_hypotheses',
        'consecutive_valid_hypotheses_without_promotion','diagnostic_hypotheses_started','diagnostic_hypotheses_completed'])
    assert all(stage['hypotheses'][k]==v for k,v in old['research_stage']['hypotheses'].items())
    assert all(sha256(ROOT/p)==h for p,h in old_results.items())
    metadata_seconds=time.perf_counter()-started
    state['budget_used']['cpu_job_wall_hours']+=metadata_seconds/3600
    state.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_FORWARD_ACTIVATION_METADATA',
        'budget_hypothesis_id':'TR12','CPU_seconds':metadata_seconds,'all_old_charges_preserved':True})
    receipt.update(status='complete',completed_at=utcnow(),policy_sha256=sha256(pp),protocol=ref(protocol_path),
        current_goal_sha256=sha256(gp),activation_CPU_seconds=metadata_seconds)
    atomic_json(receipt_path,receipt);atomic_json(sp,state)
    validate_activation(ROOT,policy,state);activation_protected_hashes(ROOT,stage['activation_receipt'])
    latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
    latest.update(at=utcnow(),current_phase=state['current_phase'],project_status='ready',next_action=state['next_action'],
        TR12_authority=auth,TR12_protocol=ref(protocol_path),TR12_activation_receipt=ref(receipt_path),
        diagnostic_hypotheses_remaining=1,budget_snapshot=state['budget_used'],current_goal_revision=revision['revision'])
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
    print({'activated':True,'hypothesis':'TR12','new_actual_target':320768,'absolute_target':369941,
        'new_phase_hours':[84,12],'project_caps':[120,60,64],'old_counters_unchanged':True,'protocol':ref(protocol_path)})


if __name__=='__main__':main()
