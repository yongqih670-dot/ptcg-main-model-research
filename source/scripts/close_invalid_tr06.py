"""Close actual exhausted TR06 and accept the real Windows archive repair."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect real repair check first')
validate_no_unreconciled_remote(root,s)
check=root/'runs/20261025T211751Z_win-archive-check_3e0eaf';m=read_json(check/'metrics.json');a=read_json(check/'analysis.json')
if not m.get('passed') or len(m['actual_Windows_long_path_RAW_and_gzip_roundtrips'])!=4 or a['complete_BO3']!=4 or a['untrained_recoverable_decisions']!=578 or a['attempts']['count']!=2 or a['PPO_updates']!=0:
    raise ValueError('Unexpected real result; inspect rather than overwrite evidence')
if s['research_stage']['completed_valid_hypotheses']!=3 or s['research_stage']['consecutive_valid_hypotheses_without_promotion']!=3:
    raise ValueError('Do not reinterpret valid counters')
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
rp=root/'research/autonomy/TR06-result.json'
if rp.exists():raise RuntimeError('TR06 already closed')
atomic_json(rp,{'at':utcnow(),'hypothesis_id':'TR06','classification':'invalid','promotion_eligible':False,
    'reason':'Original2attempts consumed: preSSHNameError then realWindows archive MAX_PATH failure. Target32768 notcompleted, nooptimization.',
    'complete_BO3':4,'untrained_recoverable_decisions':578,'trained_decisions':0,'PPO_updates':0,
    'actual_training_seconds':a['attempts']['total_seconds'],'attempts_remaining':0,
    'full_archive_run_id':m['real_source_archive'],'analysis':evidence(check/'analysis.json'),
    'actual_archive_repair':evidence(check/'metrics.json'),'entropy_effect':None,
    'valid_hypothesis_and_no_promotion_counts_remain':3,'all_original_fees_attempts_and_stops_retained':True,
    'champion_and_release_anchor_unchanged':s['champion_run_id'],'final_pool_accessed':False,
    'no_third_or_renamed_TR06_continuation':True})
row=s['research_stage']['hypotheses']['TR06'];row.update(status='invalid',classification='invalid',closed_at=utcnow(),
    promotion_eligible=False,original_training_attempts_consumed=2,remaining_original_training_attempts=0,
    result_path=rp.relative_to(root).as_posix(),result_sha256=sha256(rp))
s['research_stage']['engineering_tasks']['TR06_ACTUAL_WINDOWS_ARCHIVE_REPAIR'].update(status='completed',result_evidence=evidence(check/'metrics.json'))
s['shared_server_safety']['local_windows_archive_repair_evidence']=evidence(check/'metrics.json')
event='tr06-long-path-root-cause-and-tr07-route-20261026'
if any(x.get('id')==event for x in s['environment_compute_charges']):raise RuntimeError('Already charged')
s['environment_compute_charges'].append({'id':event,'kind':'cpu','seconds':60,'basis':'Conservative controller terminal probes, actualWindows API focused40tests and TR07 targeted55checks, registration/forensic preparation; actualrunner jobs charged separately.'})
s['budget_used']['cpu_job_wall_hours']+=60/3600
s.update(updated_at=utcnow(),current_phase='TR06_INVALID_REAL_WINDOWS_ARCHIVE_REPAIR_ACCEPTED',
    next_action='Register genuinelydistinct TR07 value_loss_coefficient0.5to0.1 from fulloriginalH002 with allotherTR02 learning settings, noTR06 entropychange or partialweights. All old attempts and stops remain closed.')
atomic_json(sp,s)
ap=root/'AGENTS.md';ap.write_text('> 2026-10-26 后续：TR06 已因本地启动包装错误与Windows长归档路径错误消耗两次原attempt，关闭invalid；保留4完整BO3/578未训练决策/零PPO更新及58文件完整归档，不得第三次或改名续跑。真实338–347字符RAW/gzip归档、完整SHA、ACK重放/冲突及长路径预算计数已通过；有效假设与连续未晋级计数仍3。下一单变量科学实验为TR07 value loss权重0.5→0.1，从原完整H002开始，不能继承TR04/TR05/TR06部分结果。\n\n'+ap.read_text(encoding='utf-8'),encoding='utf-8')
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],
    active_run_id=None,active_exec_session_id=None,active_job_identity=None,TR06_result=evidence(rp),actual_training_progress=None,
    budget_snapshot=s['budget_used'],next_action=s['next_action'])
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print({'TR06':'invalid','original_attempts_remaining':0,'valid_streak':3,'actual_Windows_archive_repair':'passed','next_scientific_variable':'value_loss_coefficient0.1'})
