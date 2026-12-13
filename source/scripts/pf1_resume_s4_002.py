"""Resume only the reconciled latest S4 state using the ordinary finite sequence."""
from pathlib import Path
from datetime import datetime
import sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.pf1_sequence import main as sequence
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118';SUPPORT=BASE/'S4-002-controller-recovery-20261119'

def main():
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];proof=read_json(SUPPORT/'RECOVERY_ACCEPTED.json');assert proof['accepted'] and not s['active_run_id'] and not s['active_job'] and not h['finite_executor']
    assert h['arms']['S3']['complete'] and h['arms']['S4']['last_run_id']==proof['source_run_id'] and h['arms']['S4']['effective_unique']==124990 and h['arms']['S4']['pending_complete_decisions']==7331
    assert sha256(ROOT/proof['latest_original_complete_state']['path'])==proof['latest_original_complete_state']['sha256']
    for ref in h['source_hashes']:assert sha256(ROOT/ref['path'])==ref['sha256'],'Accepted runtime changed'
    # Include all diagnosis/control preparation, conservatively beginning
    # before the earliest observed local diagnostic process at05:08:35 UTC.
    elapsed=time.time()-datetime.fromisoformat('2026-11-19T05:07:30+00:00').timestamp();already=sum(x['seconds'] for x in h['support_costs'] if x['kind']=='same_original_S4_002_full_terminal_archive_reconciliation');extra=max(0,elapsed-already)
    h['CPU_seconds_charged']+=extra;s['budget_used']['cpu_job_wall_hours']+=extra/3600
    h['support_costs'].append({'at':utcnow(),'kind':'S4_002_controller_recovery_preparation_outside_registered_jobs','seconds':extra,'conservative_preparation_start_UTC':'2026-11-19T05:07:30+00:00','full_archive_CPU_seconds_already_charged_excluded':already,'new_raw':0,'new_science':0})
    receipt={'at':utcnow(),'accepted_source':proof['latest_original_complete_state'],'same_original_source_generation':23,'effective_unique':124990,'optimizer_steps':823,'pending_complete_decisions':7331,'cursor':603,'runtime_hashes_all_unchanged':h['source_hashes'],'reused_real_GPU_cold_model_native_PPO_acceptance':True,'additional_engineering_raw':0,'original_failed_raw_cost_retained':True,'local_disappearance_cause':'UNCONFIRMED','same_ordinary_managed_finite_sequence_no_offline_or_detached_job':True,'CPU_preparation_outside_archive_seconds':extra,'support_code_hashes':[{'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha256(p)} for p in [ROOT/'scripts/pf1_observe_s4_002.py',ROOT/'scripts/pf1_recover_s4_002.py',Path(__file__).resolve()]]}
    path=SUPPORT/'FORWARD_RUNTIME_BOUND.json';assert not path.exists();atomic_json(path,receipt);h['S4_controller_recovery_runtime']={'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
    h['next_action']='Only original S4gen23/v16/rev823/124990/7331pending/cursor603 to163840; S3sealed166319; then fixed4920BO3/report/stop';s.update(updated_at=utcnow(),next_action=h['next_action']);atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,next_action=s['next_action'],budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l)
    sequence()
if __name__=='__main__':main()
