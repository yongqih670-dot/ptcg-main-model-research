"""Local metadata/source review only. No original revalidation, SSH or job launch."""
import hashlib,json,math,pathlib,datetime
R=pathlib.Path(__file__).resolve().parent;P=R.parents[4];BASE=R.parent;LAST=BASE/'v20_20261109_serial_authenticated_archive'
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(p,v):
    with pathlib.Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def main():
    (R/'reports').mkdir(exist_ok=True)
    policy=read(P/'research/autonomy/policy.json');state=read(P/'research/autonomy/state.json');parent=read(LAST/'reports/FINAL_COST_LEDGER.json')
    assert state['active_job'] is None and state['active_run_id'] is None and read(LAST/'FINAL_ACCEPTANCE.json')['no_active_job']
    ordinary=(policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']-state['budget_used']['cpu_job_wall_hours']-parent['cumulative_pending_hours']['CPU'])*3600
    assert ordinary>=60
    save(R/'SCOPE.json',{'status':'LOCAL_REVIEW_AND_PLAN_ONLY','source_kind':'app_delegated_user_instruction','source_chat':'00000000-0000-0000-0000-71defd97d195',
      'relayed_direct_user_text':'根据分析让主对话继续推进','scope':'Reuse completed V20, local evidence/source integration review and complete nextB4 budget/protocol draft only. No SSH/revalidation/new acceptance/GPU/B4/science.',
      'local_CPU_review_allowance_seconds':60,'bindings':{str(p.relative_to(P)):sha(p) for p in [P/'research/autonomy/policy.json',P/'research/autonomy/state.json',LAST/'FINAL_ACCEPTANCE.json',LAST/'reports/FINAL_COST_LEDGER.json']}})
    save(R/'reports/CPU-local-review.json',{'kind':'CPU','seconds':60,'method':'Conservative once-only local metadata/source compatibility, cost and protocol drafting/review/serialization allowance. No network or controlled acceptance work.'})
    v15=BASE/'v15_20261108_remaining_cpu_archive';v16=BASE/'v16_20261108_B4_forward';v13=BASE/'v13_20261108_full_B_lifecycle'
    actual=read(v15/'reports/ACTUAL_CPU_ARCHIVAL_ACCEPTANCE.json');sources={}
    for case,source in actual['sources'].items():
        files=source['files'];logs=[r for r in files if pathlib.PurePosixPath(r['path']).name.startswith(('idle-gpu-','shared-load-')) and not r['path'].endswith('.py')]
        sources[case]={'variant':source.get('variant'),'files':len(files),'raw_bytes':sum(r['bytes'] for r in files),'monitor_files':[{k:r[k] for k in ['path','bytes','sha256','missing_original_exported']} for r in logs]}
    proposal=read(v16/'reports/BUDGET_PROPOSAL.json');protocol=read(v16/'PERFORMANCE_PROTOCOL.json');gpu=read(BASE/'v18_20261109_log_archive_acceptance/reports/GPU_SERVICE_RESULT.json')
    oldTransfer=BASE/'v17_20261109_monitor_window_repair/reports'
    failed_wall=read(next(oldTransfer.glob('CPU-archive-*.json')))['seconds']
    failed_wire=next(oldTransfer.glob('wire-archive-*.stdout')).stat().st_size
    facts={'at_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'ordinary_CPU_before_review_seconds':ordinary,'ordinary_CPU_after_review_seconds':ordinary-60,
      'V15_sources':sources,'V16_old_CPU_basis':proposal,'V16_nonfile_protocol':{k:v for k,v in protocol.items() if k not in ['source_files','required_artifacts']},
      'V13_completed_GPU_seconds':read(v13/'FINAL_ACCEPTANCE.json')['actual_GPU_seconds'],
      'V18_real_GPU_monitor':gpu['monitor'],'V20_actual_session_seconds':read(next((LAST/'reports').glob('CPU-authenticated-session-attempt-*.json')))['seconds'],
      'historical_failed_wire_capacity_observation':{'received_wire_bytes':failed_wire,'actual_wall_seconds':failed_wall,'observed_wire_bytes_per_second':failed_wire/failed_wall,
        'use':'Cost/throughput capacity observation only; original transfer and acceptance remain failed.','planning_wire_floor_bytes_s':128*2**10},
      'no_connection_savings_credit_without_comparable_full_source_measurement':True}
    save(R/'reports/REVIEW_FACTS.json',facts)
    print(json.dumps({'ordinary_after60s_review':ordinary-60,'V15_source_monitor_bytes':{c:{'variant':s['variant'],'log_bytes':sum(r['bytes'] for r in s['monitor_files']),'logs':s['monitor_files']} for c,s in sources.items()},'observed_old_wire_bytes_s':failed_wire/failed_wall,'old_CPU_normalized':proposal['normalized_CPU_archival_seconds'],'gates':protocol['gates']}))
if __name__=='__main__':main()
