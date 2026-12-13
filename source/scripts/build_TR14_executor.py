"""Reuse the finite accepted executor functions with explicit new-phase metadata."""
from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/'scripts/execute_TR13.py').read_text(encoding='utf-8-sig');tree=ast.parse(source)
keep={'verify_sources','reference','idle_state','register_config','publish','run_job','audit_source','make_training','publish_volume','materialize_agent','evaluate_endpoint'}
prefix=source[:source.index('\ndef verify_sources')]
functions=[ast.get_source_segment(source,n) for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in keep]
text=prefix+'\n\n'+'\n\n\n'.join(functions)+'\n'
text=text.replace('TR13','TR14').replace('tr13_','tr14_').replace('tr13-','tr14-').replace('20261030\'','20261031\'')
text=text.replace('TR14-volume-100000-20261030','TR14-volume-100000-20261031')
text=text.replace("source=ROOT/'agents/learned/tr12-early-stop-v15'","source=ROOT/'agents/learned/tr13-volume-100000-endpoint'")
text=text.replace('GPU_cursor_difference_required=segment==1','GPU_cursor_difference_required=False')
text=text.replace('Only +100000 successful unique first-epoch decisions from full v15 state; frozen single endpoint206935.','Only +100000 effective unique first-epoch decisions from complete v28 state; fixed endpoint306957.')
text=text.replace("zero=phase['native_zero_run_id']","zero=phase['native_zero_run_id']")
text+='''
def main():
    global EXECUTOR_MANIFEST_SHA
    p=argparse.ArgumentParser();p.add_argument('--parent-source',required=True);a=p.parse_args()
    state=idle_state();phase=state['forward_phases']['TR14']
    if a.parent_source!=phase['latest_full_state_source']:raise ValueError('Latest parent changed')
    handoff=read_json(DEST/'ENGINEERING_HEAVY_JOB_YIELDED.json')
    if not handoff['all_owned_controller_processes_terminal']:raise RuntimeError('Engineering has not yielded')
    EXECUTOR_MANIFEST_SHA=sha256(DEST/'executor-source-manifest.json');verify_sources()
    lock=DEST/'executor.lock'
    with lock.open('x',encoding='utf-8') as stream:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'at':utcnow()},stream)
    executor_started=time.monotonic()
    try:
        cfg={'job_kind':'compact_audit','audit_variant':'tr14_latest_parent','hypothesis_id':'TR14_LATEST_PARENT','budget_hypothesis_id':'TR14',
            'engineering_only':True,'training_wall_seconds':1800,'previous_full_audit':phase['latest_full_state_audit'],
            'previous_catalog':phase['latest_archive_catalog'],'acceptance_reuse':phase['acceptance_reuse'],
            'primary_change':'Verify only latest v28 model/tail/cursor; reuse complete prior archive evidence.',
            'success_criteria':'Exact full state206957/28updates/pending0; inline CUDA guard remains mandatory before science.'}
        audit,proof=run_job(cfg,'tr14-v28-latest-parent',False,1800)
        state=idle_state();phase=state['forward_phases']['TR14'];phase.update(latest_full_state_audit=reference('runs/'+audit+'/metrics.json'),
            latest_archive_catalog=reference('runs/'+audit+'/verified-archive-catalog.json'),baseline_update_digest=proof['baseline_update_digest'])
        atomic_json(ROOT/'research/autonomy/state.json',state)
        for segment in range(1,3):
            if proof['actual_unique']>=TARGET:break
            config=make_training(segment,proof)
            rid,_=run_job(config,f'tr14-volume-segment-{segment:03d}',True,28800)
            _,proof=audit_source(rid,f'tr14-segment-{segment:03d}-archive')
            publish_volume(proof)
        if proof['actual_unique']<TARGET:raise RuntimeError('Finite TR14 segment allowance ended; latest full state retained')
        state=idle_state();phase=state['forward_phases']['TR14'];phase.update(training_finished=True,training_target_reached=proof['actual_unique'],
            actual_target_overshoot=proof['actual_unique']-TARGET,no_further_training=True)
        state['current_phase']='TR14_fixed_endpoint_evaluation';atomic_json(ROOT/'research/autonomy/state.json',state)
        spec=materialize_agent(proof);evaluations=evaluate_endpoint(spec)
        from ptcg_lab.tr14_analysis import finish
        finish(ROOT,proof,evaluations)
        overhead=max(0,time.monotonic()-executor_started-ATTEMPT_GROSS_SECONDS)
        state=idle_state();state['budget_used']['cpu_job_wall_hours']+=overhead/3600
        atomic_json(DEST/'executor-CPU-accounting.json',{'at':utcnow(),'CPU_job_seconds_charged':overhead,
            'method':'executor gross minus controlled-attempt gross; no duplicate charges'})
        state['forward_phases']['TR14']['executor_CPU_accounting']=reference(DEST/'executor-CPU-accounting.json')
        atomic_json(ROOT/'research/autonomy/state.json',state)
        continuation=read_json(ROOT/'research/autonomy/latest-continuation.json');continuation.update(at=utcnow(),TR14=state['forward_phases']['TR14'],budget_snapshot=state['budget_used'])
        atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
        publish('complete',actual_additional_unique=proof['new_unique'],endpoint_evaluations=evaluations)
    except BaseException as exc:
        publish('needs_controller_attention',error=type(exc).__name__+': '+str(exc),no_blind_restart=True);raise
    finally:
        if lock.exists() and read_json(lock).get('pid')==os.getpid():lock.unlink()

if __name__=='__main__':main()
'''
target=ROOT/'scripts/execute_TR14.py';assert not target.exists();ast.parse(text);target.write_text(text,encoding='utf-8')
print('Finite TR14 latest-parent/train/audit/2450BO3 executor created')
