"""Align current prose with the already authorized effective storage migration."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
root=Path(__file__).resolve().parents[1]
prefix='''> 2026-10-27 最新：用户授权迁移至私有 `/srv/storage2/project_user/ptcg-hybrid-v3`，总工作集50GiB（暂留旧副本也计入）、40GiB预警、20GiB空闲保留；默认2CPU/32GiB，上限4CPU/62GiB，GPU4–7空闲单卡。当前已登记冷复制，尚未完成恢复验收或切换；以 state.storage_migration 和真实收据为准。旧HDD1保全。TR09原首次payload正常保存v2/16679已训练+4112待训练/130完整BO3后退出，控制包装器因complete=False误判失败；failed/exit1/6278.281秒费用保留，原第二次未启动，禁止fresh重启/增加attempt。TR04–08仍关闭。最新目标为实际提交PPO的唯一真实自博弈决策≥10M，完整游戏/BO3/采样/训练/PPO更新分别报告。详见 [HDD2迁移与吞吐方案](D:/Pokemon%20PTCG/research/proposals/transformer_rl_v3/HDD2_THROUGHPUT_PLAN.md)。本次不重置旧预算、run、停滞、失败和最终预留；下方旧“正在执行/仅HDD1/10GiB”等属于历史。

'''
for relative in ['AGENTS.md','research/AUTONOMOUS_RESEARCH.md','research/proposals/transformer_rl_v3/PLAN.md',
                 'research/proposals/transformer_rl_v3/HYBRID_EXECUTION.md','research/proposals/transformer_rl_v3/SHARED_SERVER_SAFETY.md']:
    path=root/relative;old=path.read_text(encoding='utf-8')
    if not old.startswith('> 2026-10-27 最新：用户授权迁移至私有'):
        path.write_text(prefix+old,encoding='utf-8')
print({'goal_documents_aligned':5,'platform_goal_changed':False,'server_switch_claimed':False})
