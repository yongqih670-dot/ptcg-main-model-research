"""One prospective activation of the direct resource-sharing instruction."""
from pathlib import Path
import copy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.shared_capacity import AUTH,PROFILE
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030'
state_path=ROOT/'research/autonomy/state.json';policy_path=ROOT/'research/autonomy/policy.json'
state=read_json(state_path);policy=read_json(policy_path);phase=state['forward_phases']['TR13']
assert not state.get('active_run_id') and not state.get('active_job')
assert phase.get('resource_authority') is None and sha256(ROOT/AUTH['path'])==AUTH['sha256']
assert phase.get('actual_unique',106935)==106935 and not phase.get('native_GPU_acceptance')
before={}
for path in [state_path,policy_path,ROOT/'research/autonomy/latest-continuation.json',ROOT/'research/autonomy/CURRENT_GOAL.md']:
    dest=DEST/'before-shared-capacity'/path.name;dest.parent.mkdir(exist_ok=True)
    if dest.exists():assert dest.read_bytes()==path.read_bytes()
    else:
        with dest.open('xb') as f:f.write(path.read_bytes())
    before[path.relative_to(ROOT).as_posix()]={'path':dest.relative_to(ROOT).as_posix(),'sha256':sha256(dest)}
config=read_json(DEST/'configs/tr13-native-v15-two-point-repair.json')
config['shared_capacity']=copy.deepcopy(PROFILE)
config['primary_change']='Directly authorized measured capacity sharing and CPU adaptation; zero-update two-point full-v15 acceptance.'
config_path=DEST/'configs/tr13-native-v15-capacity-sharing.json';atomic_json(config_path,config)
import hashlib,json
registry_path=ROOT/'research/autonomy/TR13-approved-configurations.json';registry=read_json(registry_path)
digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
registry['configs'][digest]={'path':config_path.relative_to(ROOT).as_posix(),'sha256':sha256(config_path),'registered_at':utcnow()}
atomic_json(registry_path,registry)
phase.update(resource_authority=AUTH,resource_profile=PROFILE,
    remote_configuration_template={'path':config_path.relative_to(ROOT).as_posix(),'sha256':sha256(config_path)})
phase['raw_limits']['engineering_run_ids']=8
phase['resource_revision_closed_zero_run']='20261030T043759Z_tr13-native-v15-two-point-repair_ccf5af'
policy['forward_authorizations']['TR13_shared_capacity']=AUTH
state['current_phase']='TR13_capacity_sharing_difference_acceptance';state['updated_at']=utcnow()
atomic_json(policy_path,policy);atomic_json(state_path,state)
with (ROOT/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
    f.write('\n\n## 17. 2026-10-30 本线程直接授权按剩余资源继续运行\n\n'
        '用户明确补充：同卡出现其他进程，只要剩余资源仍支持实验，或下调CPU至1、2核后能推进，就继续推进、无需等待。本条及哈希绑定授权 '
        '`authorizations/TR13-shared-capacity-continue-20261030.json` 前向覆盖第16节的启动必须空闲及共租例外限制。'
        '仍限GPU4–7单卡，优先空闲卡；无空闲卡时按真实余量准入，同卡其他PID本身不再构成暂停理由。'
        'CPU配额在原4核上限内动态选择4/2/1核，只调整本项目精确身份服务的运行时配额；48GiB内存和10GiB显存上限不增。'
        '至少保留2GiB空闲显存、可用GPU预算至少4GiB、主机可用内存至少8GiB；共享GPU时在PPO操作之间按25%目标占空比协作让步，'
        '仅实测让步睡眠记为共享等待。原始墙钟、实证等待、净执行分别保留，实际CPU采样不豁免。'
        '资源不足、监控失效、身份未知、存储/费用门禁及用户停止继续生效；不影响其他进程，不使用sudo或更改共享环境。'
        '旧规则下第二个零更新作业通过本项目控制文件结束，未新增样本或优化更新；旧票据/失败/费用/等待不改写。'
        '工程登记上限7前向增至8，仅容纳此次用户资源规则修订所需差异验收；科学4训练/3评测raw、GPU24/CPU8/合计32小时及项目预留不变。'
        '100000有效唯一决策、固定206935终点、PPO/对手/精度/2450BO3评测及完整恢复约束均不变。\n')
cont=read_json(ROOT/'research/autonomy/latest-continuation.json')
cont.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=None,budget_snapshot=state['budget_used'],TR13=phase,
    next_action='Execute third zero-update full-state acceptance under direct capacity-sharing authority, then the bounded authorized +100000 stage and fixed endpoint evaluation.')
atomic_json(ROOT/'research/autonomy/latest-continuation.json',cont)
atomic_json(DEST/'shared-capacity-activation-receipt.json',{'at':utcnow(),'authority':AUTH,'before':before,
    'configuration':{'path':config_path.relative_to(ROOT).as_posix(),'sha256':sha256(config_path)},
    'closed_old_rule_run':phase['resource_revision_closed_zero_run'],'science_unchanged':True,'no_second_controller_or_goal':True})
print(config_path.relative_to(ROOT).as_posix())
