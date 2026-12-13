import pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from common import *
def main():
    (R/'reports').mkdir(exist_ok=True)
    policy=read(P/'research/autonomy/policy.json');state=read(P/'research/autonomy/state.json');parent=read(OLD/'reports/FINAL_COST_LEDGER.json')
    remaining={k:(policy['budget'][k.lower()+'_job_wall_hours_max']-policy['budget'][k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-parent['cumulative_pending_hours'][k])*3600 for k in ['CPU','GPU']}
    assert remaining['CPU']>=3000 and remaining['GPU']>=1200
    assert state['active_run_id'] is None and state['active_job'] is None and read(OLD/'FINAL_ACCEPTANCE.json')['no_active_job']
    save(R/'SCOPE.json',{'status':'DIRECT_USER_AUTHORIZED_NEW_BOUNDED_LOG_ARCHIVE_ACCEPTANCE','source_kind':'primary_user_message',
      'direct_human_text':'先集中修复日志容量预测和归档链路，补齐完整原件，再在现有累计预算内做一次有时限的真实 GPU 验收；失败即停，不自动追加验收或 B 四案，保留全部结果和费用。',
      'CPU_seconds_max':3000,'one_GPU_whole_seconds_max':1200,'GPU_attempts_max':1,
      'GPU_validation':'Only monitored isolated FP32 diagnostic load900s, saving and normal exit, followed by complete original archival. No full8335/PPO/science; unchanged V13 real PPO/cold and V15 archive evidence reused.',
      'CPU_archive_RPC_max':8,'CPU_archive_RPC_whole_seconds_max':180,'GPU_index':4,'GPU_uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e',
      'old_full_originals_must_be_complete_before_GPU':True,'actual_required_chain_failure_stops_no_auto_retry':True,
      'two_trace_physical_plus_metadata_growth_bytes':96*2**20,'local_server_hard_GiB':240,'free_disk_GiB':20,
      'no_global_policy_revision':True,'no_B4_science_Goal_chat_agent_or_heartbeat':True,'all_previous_results_attempts_fees_retained':True,
      'ordinary_remaining_seconds_at_registration':remaining,
      'bindings':{str(p.relative_to(P)):sha(p) for p in [P/'research/autonomy/policy.json',P/'research/autonomy/state.json',OLD/'FINAL_ACCEPTANCE.json',OLD/'reports/FINAL_COST_LEDGER.json']}})
    save(R/'reports/CPU-registration.json',{'kind':'CPU','seconds':60,'method':'Conservative bounded initial source/ledger/control-chain review and registration allowance','science_credit':0})
    save(R/'reports/OLD_SOURCE.json',{'case':read(OLD/'reports/CASE.json')['case'],'manifest_sha256':read(OLD/'reports/deploy-result.json')['manifest_sha256'],'version':17})
    print(json.dumps({'remaining_seconds':remaining,'new_caps_seconds':{'CPU':3000,'GPU':1200},'scope_sha256':sha(R/'SCOPE.json')}))
if __name__=='__main__':main()
