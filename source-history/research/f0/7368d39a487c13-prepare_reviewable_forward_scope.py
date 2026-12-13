"""Actual-cost based proposal only: no permission, freeze, or GPU launch."""
import datetime,json,math,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,read_job_report
from accounting import availability

def main():
    began=time.monotonic();proof=read(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json')
    assert proof['status']=='PASS_CPU_CONTROL_REPAIR_ONLY'
    old=ROOT.parent/'v8_20261108_idle_GPU4'
    failed_seconds=read(old/'reports/job-framework-v8-20261108T030742Z-83125c5af8/receipt.json')['charged_seconds']
    raw=read_job_report(ROOT/'reports'/('job-'+proof['case']))
    cpu_tail=raw['summary']['actual_wall_seconds']
    # Deliberately count the entire actual zero-update CPU cut in addition to
    # the old GPU duration, even though some original final-save work overlaps.
    # This is a conservative engineering bound, never a substituted timing.
    measured_sum=failed_seconds+cpu_tail
    unrounded_seconds=1.3*measured_sum+240
    whole=math.ceil(unrounded_seconds/300)*300
    census=read(ROOT/'reports/PLANNING_CENSUS.json')
    remaining=availability(planning_api_version=4)
    remaining['CPU']-=90/3600  # Protect the final closure audit before sizing.
    CPU_ceiling=4.5
    CPU_extra=math.ceil(max(0,CPU_ceiling-remaining['CPU']))
    assert remaining['GPU']>4*whole/3600
    assert census['old_240GiB_local_fits'] and census['prospective_256GiB_server_would_fit']
    row={
        'schema':1,'status':'DRAFT_REQUIRES_NEW_PRIMARY_USER_AUTHORITY_NO_GPU_ADMISSION',
        'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'scope':'Reuse every original A4 in order; exactly four new complete B cases, no replacement',
        'new_B_order':['baseline','candidate','candidate','baseline'],
        'fixed_GPU':{'index':4,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e','idle_start_required':True,'external_processes_allowed':False,'on_foreign_appearance':'Stop only this project job; retain invalid round and all fees'},
        'whole_case_seconds':whole,'runtime_seconds':whole-240,'startup_terminal_reserve_seconds':240,
        'new_B4_GPU_seconds_max':4*whole,
        'cost_basis':{'actual_failed_GPU_B0_seconds':failed_seconds,'actual_CPU_full_size_zero_update_tail_seconds':cpu_tail,'overlap_conservatively_not_subtracted':True,'margin_factor':1.3,'startup_terminal_seconds':240,'unrounded_whole_seconds':unrounded_seconds,'rounding':'up to five minutes'},
        'local_hard_GiB':240,'local_warning_GiB':200,'server_hard_GiB_requested':256,'server_warning_GiB_requested':200,'physical_free_GiB':20,
        'complete_B4_capacity_forecast_sha256':sha(ROOT/'reports/PLANNING_CENSUS.json'),
        'current_projected_local_GiB':census['local_projected_GiB'],'current_projected_server_GiB':census['server_projected_GiB'],
        'prospective_engineering_CPU_seconds_max':int(CPU_ceiling*3600),'CPU_job_seconds_max':1800,
        'prospective_project_CPU_cap_hours_requested':77+CPU_extra,'old_project_CPU_cap_hours':77,
        'new_scoped_CPU_increment_hours_requested':CPU_extra,'global_policy_not_modified':True,
        'project_GPU_cap_hours':184,'final_protected_GPU_hours':8,'final_protected_CPU_hours':12,'final_protected_research_raw':6,
        'unchanged_gates':{'B_median_reduction_min':.15,'A_regression_max':.05,'numeric_probability_selected_logp_value':1e-4,'full_state_Adam_next_step':5e-6,'discrete_and_all_RNG':'exact','reliable_full_graph_ACK_gap_seconds':800,'monitor_max_age_seconds':5,'monitor_min_coverage':.99,'own_GPU_MiB_max':10240,'GPU_physical_free_MiB_min':20480,'local_RAM_start_GiB':11,'local_RAM_runtime_GiB':8},
        'SSH_preinitialize':{'maximum_pre_packet_attempts':3,'maximum_pre_packet_seconds':30,'retry_after_any_job_data':False,'all_time_charged_to_original_case':True},
        'same_scientific_inputs_architecture_PPO_native_environment':True,
        'historical_A_GPU6_new_B_GPU4_and_execution_period_difference_disclosed':True,
        'no_cross_arm_pooled_or_universal_speedup_claim':True,
        'all_previous_failures_results_originals_fees_retained':True,
        'old_invalid_V6_V7_V8_GPU_seconds_total':1216.421+1231.375+failed_seconds,
        'CPU_stopped_stress_seconds_retained':read(ROOT/'reports/job-framework-v9-20261108T054706Z-ebd9330d4e/receipt.json')['charged_seconds'],
        'CPU_tail_acceptance_sha256':sha(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json'),
        'corrected_full_worker_sha256':sha(ROOT/'full_worker.py'),
        'GPU_authority':False,'scientific_training_authorized':False,'formal_enablement':False,'science_credit':0,
        'why_new_authority_required':'Frozen V8 invalidation prohibits substituting its failed first B. Its135minute/9hour/240GiB authority cannot be transferred to a new full round or enlarged caps.'}
    save_new(ROOT/'reports/FORWARD_SCOPE_PROPOSAL_DRAFT.json',row)
    save_new(ROOT/'reports/preparation-reviewable-proposal.json',{'aggregation_id':'framework-v9-reviewable-proposal','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
    print(json.dumps(row))
if __name__=='__main__':main()
