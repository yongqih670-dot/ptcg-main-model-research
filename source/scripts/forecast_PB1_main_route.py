"""Measured bounded forecast; no run, authority amendment or test access."""
from pathlib import Path
from datetime import datetime
import json,math,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    s=read_json(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB1'];p=read_json(ROOT/'research/autonomy/policy.json')
    if s.get('active_job') or s.get('active_run_id') or ph['arms']['BC'].get('positive_optimizer_state_exists'):raise ValueError('Before main outcomes, idle only')
    cp=ROOT/ph['PPO_arm_difference_acceptance']['C']['path'];accepted=read_json(cp)
    if not accepted['complete']:raise ValueError('Actual C required')
    cr=ROOT/'runs'/accepted['actual_GPU_source_run_id'];cm=read_json(cr/'metrics.json')
    aux=ph['arms']['OPPONENT_BC'];ap=ROOT/aux['latest_full_archive_audit']['path'];audit=read_json(ap)
    logs=audit['supervised_state']['logs'];segments={}
    for row in logs:segments.setdefault(row['input_parity_reports'][0]['source_run_id'],[]).append(row)
    elapsed=0;spacings=[]
    for rows in segments.values():
        gaps=[(datetime.fromisoformat(b['input_parity']['at'])-datetime.fromisoformat(a['input_parity']['at'])).total_seconds() for a,b in zip(rows,rows[1:])]
        spacings.extend(gaps);elapsed+=sum(gaps)
    # Include one full mean interval for the first batch in each actual raw;
    # never extrapolate only the faster final batch. All within-raw checkpoint
    # and transport stalls remain in the measured spacing.
    elapsed+=sum(spacings)/len(spacings)*len(segments)
    bc_rate=elapsed/audit['supervised_state']['nonforced_exposures']
    main=read_json(ROOT/ph['compiled_supervised_datasets']['BC']['path'])
    from ptcg_lab.pb1_bc_cursor import begin
    order=begin(main['train_groups'],2026110902,256)['group_order']
    pilot=480;target=8192
    exposure=[sum(g['metadata']['nonforced'] for i in order[:n] for g in main['train_groups'][i]['games']) for n in (pilot,960)]
    catalog=read_json(ap.parent/'verified-archive-catalog.json')
    model_bytes=max(row['ack']['bytes'] for row in catalog['objects'] if row['ack']['object'].startswith('objects/model-'))
    timing=read_json(cr/'phase-timing-controller.json')
    acatalog=read_json(cr/'postflight'/cr.name/'verified-archive-catalog.json')
    large=sum(row['ack']['bytes'] for row in acatalog['objects'] if row['ack']['bytes']>60*2**20)
    transport=large/timing['exclusive_seconds']['archive_receive_compress_and_verify']
    bc_work=exposure[-1]*bc_rate
    cadence=[]
    for source_id in segments:
        cadence.extend(json.loads(line) for line in (ROOT/'runs'/source_id/'remote-results/framework-v2-cadence.jsonl').read_text(encoding='utf-8').splitlines() if line)
    steady=[r['reliable_commit_gap_seconds'] for r in cadence if (r.get('reliable_commit_gap_seconds') or 0)>400]
    # Plan fresh state objects5% faster than the fastest actual steady BC
    # completion interval, rounded down; retain four extra endpoint objects.
    model_interval=math.floor(.95*min(steady)/10)*10
    bc_model_objects=math.ceil(bc_work/model_interval)+4
    bc_archive=bc_model_objects*model_bytes
    input_bytes=235*2**20
    bc_total=max(bc_work,bc_archive/transport)+input_bytes/transport+1000+1200+600+100
    sample_rate=cm['collect_seconds_this_attempt']/cm['pending_decisions']
    ppo_steps=2*math.ceil(target/256)
    ppo_work=target*sample_rate+ppo_steps*cm['optimizer_step_host_seconds_this_attempt']+target/288*16
    ppo_model_objects=math.ceil(ppo_steps*cm['optimizer_step_host_seconds_this_attempt']/500)+2
    ppo_archive=ppo_model_objects*model_bytes+target/288*(2*2**20)+2*27*2**20
    ppo_total=max(ppo_work,ppo_archive/transport)+500+200+600
    gpu=1.3*(bc_total+2*ppo_total+1800)
    native_after=ROOT/'runs/20261110T054145Z_pb1-auxiliary-after-001_7ee621'
    native_seconds=sum(x.get('counted_execution_seconds',x['seconds']) for x in read_json(native_after/'attempts.json'))/60*5000
    cpu=1.3*(native_seconds+1800+1000+800+3600+1000)
    D_engineering_growth_with_margin=1.3*(cm['project_growth_bytes']+52*2**20)
    server_growth=bc_archive+2*ppo_archive+input_bytes+5*32*2**20+256*2**20+D_engineering_growth_with_margin
    server_headroom=min(271213448550-cm['peak_workspace_bytes'],cm['minimum_free_bytes']-20*2**30)
    local_growth=13*2**30
    budget=s['budget_used'];baseline=ph['baseline_budget_used'];gpu_left=(ph['GPU_hours_max']-budget['gpu_job_wall_hours']+baseline['gpu_job_wall_hours'])*3600
    cpu_left=(ph['CPU_hours_max']-budget['cpu_job_wall_hours']+baseline['cpu_job_wall_hours'])*3600
    local_headroom=(240-budget['new_workspace_artifacts_gib'])*2**30
    fits=(gpu<=gpu_left and cpu<=cpu_left and server_growth<=server_headroom and local_growth<=local_headroom
          and 4<=ph['raw_limits']['training']-len(ph['training_run_ids']) and 6<=ph['raw_limits']['evaluation']-len(ph['evaluation_run_ids']))
    final_ok=(budget['gpu_job_wall_hours']+gpu/3600<=p['budget']['gpu_job_wall_hours_max']-8
              and budget['cpu_job_wall_hours']+cpu/3600<=p['budget']['cpu_job_wall_hours_max']-12
              and budget['executed_research_experiments']+10<=p['budget']['executed_research_experiments_max']-6)
    engineering={'required_future_actual_cases':['D'],'required_new_slots':1,
        'currently_confirmed_ceiling':ph['raw_limits']['engineering'],'already_used':len(ph['engineering_run_ids']),
        'available_now':ph['raw_limits']['engineering']-len(ph['engineering_run_ids']),
        'raw12_only_question_pending':ph['raw_limits']['engineering']<12,
        'no_engineering_cap_increased_by_forecast':True,'D_and_all_C_D_science_remain_held_until_actual_admission':True}
    out=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/MAIN_ROUTE_MEASURED_FORECAST_002.json'
    if out.exists():raise FileExistsError('Immutable pre-outcome forecast')
    result={'at':utcnow(),'complete':True,'BC_pilot_BO3':pilot,'BC_final_BO3':960,'PPO_target_per_arm':target,
        'measured_actual_C_procedure':ref(cp),'actual_C_GPU_metrics':ref(cr/'metrics.json'),'actual_auxiliary_full_logs':ref(ap),
        'cost_margin_factor':1.3,'planned_GPU_seconds_with_margin':gpu,'planned_CPU_seconds_with_margin':cpu,
        'remaining_GPU_seconds':gpu_left,'remaining_CPU_seconds':cpu_left,'planned_training_raws':4,'planned_evaluation_raws':6,
        'future_D_engineering_admission':engineering,'all_final_reserves_protected':final_ok,
        'phase_compute_storage_and_research_raw_caps_fit':fits,
        'observed_BC_seconds_per_nonforced_including_within_raw_stalls':bc_rate,
        'observed_current_large_original_archive_bytes_per_second':transport,
        'BC_fixed_prefix_nonforced_exposures':exposure,'BC_projected_compute_seconds':bc_work,
        'BC_projected_full_original_model_objects':bc_model_objects,'BC_projected_total_seconds':bc_total,
        'actual_steady_BC_reliable_completion_intervals_seconds':steady,'planning_model_interval_seconds':model_interval,
        'D_engineering_growth_with_margin_bytes':D_engineering_growth_with_margin,
        'server_capacity_admission_headroom_bytes_included':256*2**20,
        'future_C_D_per_job_reserved_growth_bytes':768*2**20,
        'previous_immutable_forecast':ref(out.with_name('MAIN_ROUTE_MEASURED_FORECAST.json')),
        'forward_correction':'Include D engineering copies and the complete256MiB capacity headroom; derive model-object cadence from actual steady BC completions rather than an assumed400s.',
        'PPO_projected_seconds_per_arm':ppo_total,'PPO_projected_positive_steps_per_arm_before_KL_skips':ppo_steps,
        'server_projected_new_bytes':server_growth,'server_stricter_phase_and_physical_reserve_headroom_bytes':server_headroom,
        'local_projected_new_bytes':local_growth,'local_hard_cap_headroom_bytes':local_headroom,
        'no_shared_wait_exemption_assumed_for_future_work':True,
        'nominal_training_raw_plan':['main_BC_to480','latest_BC480_to960','original_C_to8192','original_D_to8192'],
        'forecast_is_not_guaranteed_runtime_or_authority_for_extra_continuation':True,
        'if_actual_checkpoint_backpressure_or_soft_stop_requires_extra_raw_ask_before_launch':True,
        'no_wins_used_for_volume_selection':True,'smaller_first_PPO_budget_selected_for_owned_storage_headroom':True,
        'all_original_fees_and_failures_retained':True}
    atomic_json(out,result);print({'forecast':ref(out),'compute_and_research_raw_and_storage_fit':fits,'final_reserves':final_ok,
        'GPU_hours_with_margin':gpu/3600,'CPU_hours_with_margin':cpu/3600,'server_GiB_projected':server_growth/2**30,
        'server_GiB_available':server_headroom/2**30,'D_engineering_question_pending':engineering['raw12_only_question_pending']})
    if not fits or not final_ok:raise ValueError('Do not freeze an infeasible route')
if __name__=='__main__':main()
