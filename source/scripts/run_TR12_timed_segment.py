"""One finite segment and terminal evidence collection, owned by this chat.

No repeated training, timer, new Goal, hypothesis or automatic optimization.
Every heavy operation uses the canonical dispatcher and its original lock.
"""
import os,subprocess,sys,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_prefix import canonical_hash

def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT,s)
    assert s['forward_phases']['TR12']['training_run_ids']==['20261028T060043Z_tr12-volume-segment-001_a709d8']
    prior=read_json(ROOT/'research/autonomy/latest-continuation.json').get('finite_pipeline_process')
    if prior and psutil.pid_exists(prior['pid']):
        try:assert abs(psutil.Process(prior['pid']).create_time()-prior['created'])>.02,'Original controller is still alive'
        except psutil.NoSuchProcess:pass
    path=ROOT/'research/autonomy/engineering/TR12-timed-segment-002-pipeline.json'
    review=s['shared_server_safety']['TR12_volume_entrypoint_review']
    assert sha256(ROOT/review['path'])==review['sha256']
    frozen=dict(read_json(ROOT/review['path'])['sources'])
    for name in ('scripts/run_TR12_timed_segment.py','scripts/report_TR12_phase_timing.py',
        'scripts/prepare_TR12_source_audit.py','scripts/TR12_acceptance_steps.py','ptcg_lab/volume_results.py',
        'research/autonomy/policy.json','configs/TR12/segment-002.json'):
        frozen[name]=sha256(ROOT/name)
    plan={'at':utcnow(),'status':'starting','controller_thread_id':s['controller_thread_id'],
        'process':{'pid':os.getpid(),'created':psutil.Process().create_time()},'steps':[],
        'sources':frozen,'single_segment_only':True,'no_Goal_chat_agent_heartbeat':True,
        'phase_timing_review_required_before_next_training':True}
    with path.open('x',encoding='utf-8') as f:__import__('json').dump(plan,f,ensure_ascii=False,indent=2)
    def save(status):
        plan.update(at=utcnow(),status=status);atomic_json(path,plan)
        print({'at':plan['at'],'stage':status},flush=True)
    def idle():
        state=read_json(sp)
        assert not state.get('active_job') and not state.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
        validate_no_unreconciled_remote(ROOT,state);return state
    def command(args,limit):
        if any(sha256(ROOT/n)!=h for n,h in frozen.items()):raise RuntimeError('Pinned control/policy source changed')
        state=idle();cpu_before=state['budget_used']['cpu_job_wall_hours'];began=time.monotonic()
        entry={'at':utcnow(),'args':args};plan['steps'].append(entry);save('executing_'+Path(args[0]).stem)
        with path.with_suffix('.steps.log').open('a',encoding='utf-8') as log:
            result=subprocess.run([sys.executable,'-B',*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=limit)
        entry.update(exit_code=result.returncode,gross_seconds=time.monotonic()-began);atomic_json(path,plan)
        state=idle()
        if args[0]!='scripts/run_experiment.py' and state['budget_used']['cpu_job_wall_hours']==cpu_before:
            state['budget_used']['cpu_job_wall_hours']+=entry['gross_seconds']/3600
            state.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_TIMED_PIPELINE_CONTROL_STEP',
                'budget_hypothesis_id':'TR12','CPU_seconds':entry['gross_seconds'],'command':args})
            atomic_json(sp,state)
        if result.returncode:raise RuntimeError('Controlled step failed: '+args[0])
        return state
    try:
        frame=read_json(ROOT/'research/autonomy/engineering/TR12-frame-segment-002.json')
        assert frame['full_initialize_frame_bytes']<=frame['frame_limit']
        assert frame['config_sha256']==sha256(ROOT/'configs/TR12/segment-002.json')
        s.update(current_phase='TR12_TIMED_SEGMENT_002_STARTING',updated_at=utcnow(),
            next_action='Run one timed segment with the activated wait-exempt clock and then collect terminal/archive/timing evidence.')
        s['budget_used']['cpu_job_wall_hours']+=2.0500177/3600
        s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_SEGMENT_002_EXACT_FRAME_PREFLIGHT',
            'budget_hypothesis_id':'TR12','CPU_seconds':2.0500177,
            'evidence':{'path':'research/autonomy/engineering/TR12-frame-segment-002.json',
                        'sha256':sha256(ROOT/'research/autonomy/engineering/TR12-frame-segment-002.json')}})
        atomic_json(sp,s)
        cp=ROOT/'research/autonomy/latest-continuation.json';continuation=read_json(cp)
        continuation.update(at=utcnow(),finite_pipeline_process=plan['process'],
            finite_pipeline_progress=path.relative_to(ROOT).as_posix(),local_pipeline_original_process_alive=False,
            TR12_next_segment_route_review_pending=False,TR12_timed_pipeline_live=True,
            next_action='One timed TR12 segment under wait-exempt limits, then terminal/archive source audit and timing report; review before another segment.')
        atomic_json(cp,continuation)
        state=command(['scripts/run_experiment.py','--config','configs/TR12/segment-002.json',
            '--label','tr12-volume-segment-002-timed','--research','--wall-seconds','28800'],86400+1800)
        rid=state['forward_phases']['TR12']['training_run_ids'][-1];plan['training_run_id']=rid
        run=ROOT/'runs'/rid;cfg=read_json(run/'config.json')
        assert canonical_hash(cfg)==canonical_hash(read_json(ROOT/'configs/TR12/segment-002.json'))
        attempt=read_json(run/'attempts.json')[-1]
        assert attempt['status'] in ('completed','checkpointed') and attempt['exit_code']==0
        command(['scripts/report_TR12_phase_timing.py','--run',rid],300)
        metrics=read_json(run/'metrics.json');endpoint=bool(metrics.get('complete')) and metrics.get('unique_PPO_trained_decisions',0)>=369941
        if endpoint:
            command(['scripts/TR12_acceptance_steps.py','register-audit'],300)
            state=command(['scripts/run_experiment.py','--config','configs/TR12/endpoint-audit.json',
                '--label','tr12-fixed-endpoint-full-archive-audit','--wall-seconds','1800'],1900)
        else:
            state=command(['scripts/prepare_TR12_source_audit.py','--source',rid],300)
            index=len([k for k in state['research_stage']['engineering_tasks'] if k.startswith('TR12_SOURCE_AUDIT_')])
            state=command(['scripts/run_experiment.py','--config',f'configs/TR12/source-audit-{index:03d}.json',
                '--label','tr12-segment-002-full-source-archive','--wall-seconds','1800'],1900)
        audit=state['last_run_id'];m=read_json(ROOT/'runs'/audit/'metrics.json')
        assert m['complete']
        if endpoint:
            assert m['training_run_id']==rid and m['full_model_optimizer_global_CUDA_CPU_sampler_RNG_present']
            state=command(['scripts/TR12_acceptance_steps.py','commit-audit','--audit',audit],300)
            actual=49173+m['new_actual_unique_PPO_decisions']
        else:
            assert m['source_run_id']==rid and m['all_full_state_and_pending_archives_verified']
            actual=m['actual_unique_PPO_decisions']
        ref=lambda p:{'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
        plan.update(source_audit_run_id=audit,actual_unique_decisions=actual,
            timing_report=ref(run/'phase-timing-report.json'),source_audit=ref(ROOT/'runs'/audit/'metrics.json'))
        state['forward_phases']['TR12']['latest_verified_segment']={'run_id':rid,'audit':plan['source_audit'],
            'actual_unique_decisions':actual,'timing_report':plan['timing_report']}
        state.update(current_phase='TR12_SEGMENT_002_COMPLETE_TIMING_REVIEW_REQUIRED',updated_at=utcnow(),
            next_action='Inspect real phase costs and exact full-state evidence; validate one justified engineering optimization before another training segment.')
        if endpoint:state.update(current_phase='TR12_FIXED_ENDPOINT_READY_FOR_FROZEN_EVALUATION',
            next_action='The fixed training endpoint is complete; inspect timing/health and execute the frozen5650BO3 evaluation protocol without further training.')
        atomic_json(sp,state)
        continuation=read_json(cp);continuation.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=None,
            budget_snapshot=state['budget_used'],TR12_timed_pipeline_live=False,next_action=state['next_action'],
            TR12_verified_lineage_actual_unique_decisions=actual,
            TR12_verified_new_actual_unique_decisions=actual-49173,
            TR12_latest_segment_timing=plan['timing_report'],TR12_latest_segment_source_audit=plan['source_audit'])
        atomic_json(cp,continuation);save('complete_timing_review_required')
    except Exception as exc:
        plan['error']=type(exc).__name__+': '+str(exc);save('stopped_for_reconciliation')
        raise

if __name__=='__main__':main()
