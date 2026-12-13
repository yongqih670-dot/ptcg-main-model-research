"""Close only the amended fixed-sample diagnostic; no promotion or submission."""
import argparse,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.TR12_acceptance_steps import validate_evaluation,ref
from ptcg_lab.volume_statistics import primary,secondary
from ptcg_lab.stage_control import close_hypothesis

def main():
    start=time.monotonic();ap=argparse.ArgumentParser()
    for name in ['smoke','primary','development']:ap.add_argument('--'+name,required=True)
    a=ap.parse_args();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    phase=s['forward_phases']['TR12'];assert phase['no_further_training']
    proof=phase['full_early_stop_recovery_acceptance'];assert sha256(ROOT/proof['path'])==proof['sha256'] and read_json(ROOT/proof['path'])['complete']
    p=ROOT/'runs'/a.primary;d=ROOT/'runs'/a.development;sm=ROOT/'runs'/a.smoke
    assert p.name in phase['evaluation_run_ids'] and d.name in phase['evaluation_run_ids']
    pc,prows,pg=validate_evaluation(p,'TR12_primary_fixed_opponent',3200,2026102800)
    dc,drows,dg=validate_evaluation(d,'TR12_secondary_development',2400,2026202800)
    sc,srows,sg=validate_evaluation(sm,'TR12_engineering_smoke',50,2026302800)
    assert pc['bootstrap_seed']==2026102801 and dc['bootstrap_seed']==2026102802
    for config in [pc,dc,sc]:assert config['early_stop_protocol']==phase['early_stop_protocol']
    main_result=primary(pg);opponents=[x['reference']['id'] for x in dc['matchups'][::3]]
    dev=secondary(dg,opponents)
    primary_class='improved' if main_result['learning_signal_passed'] else 'regressed' if main_result['ci95'][1]<0 else 'inconclusive'
    # This diagnostic has no independent qualification/promotion permission.
    classification='regressed' if main_result['ci95'][1]<0 else 'inconclusive'
    panel={'at':utcnow(),'complete':True,'classification':classification,'primary_classification':primary_class,
        'promotion_eligible':False,'primary':main_result,'secondary':dev,'no_automatic_promotion':True,
        'original_volume_goal_complete':False,'user_early_stop_protocol':phase['early_stop_protocol'],
        'primary_config':ref(p/'config.json'),'primary_series':ref(p/'series.jsonl'),
        'secondary_config':ref(d/'config.json'),'secondary_series':ref(d/'series.jsonl')}
    atomic_json(p/'panel-analysis.json',panel)
    failures=[]
    for cell in pc['matchups']:
        losses=sorted([x for x in prows if x['cell_id']==cell['cell_id'] and x['result']=='loss'],key=lambda x:x['series_id'])[:4]
        failures.extend({k:x.get(k) for k in ['cell_id','series_id','candidate_seat','result','games','statuses']} for x in losses)
    atomic_json(p/'failure-review.json',{'at':utcnow(),'selection':'First4losses perprimaryarm, fixed seriesid order, no checkpoint selection.',
        'cases':failures,'public_terminal_summaries_only':True,'tactical_cause_not_inferred_from_terminal_outcome':True})
    protected={k:s[k] for k in ['champion_run_id','release_anchor_run_id','goal_id']}
    row=close_hypothesis(ROOT,read_json(ROOT/'research/autonomy/policy.json'),s,'TR12',p.name)
    assert not row['promotion_eligible'] and all(s[k]==v for k,v in protected.items())
    row.update(training_status='stopped_by_user',original_training_target_complete=False,closed_no_reopen=True,
               primary_learning_classification=primary_class,learning_signal_passed=main_result['learning_signal_passed'])
    cpu=read_json(ROOT/phase['early_stop_recovery']['path']);ledger=read_json(ROOT/'research/autonomy/CURRENT_VOLUME.json')
    assert ledger['actual_unique_training_decisions']==745627 and ledger['total_committed_PPO_updates']==95
    phase.update(status='complete',training_status='stopped_by_user',completed_at=utcnow(),
                 original_volume_goal_complete=False,completed_independent_BO3=5650)
    counts={}
    for label,rows in [('primary',prows),('development',drows),('smoke',srows)]:
        counts[label]={result:sum(x['result']==result for x in rows) for result in ['win','draw','loss']}
    report={'at':utcnow(),'hypothesis':'TR12','current_diagnostic_complete':True,'classification':classification,
        'primary_learning_classification':primary_class,'training_status':'stopped_by_user',
        'original_training_target_complete':False,'actual_additional_unique_decisions':57762,'original_additional_target':320768,
        'training_target_fraction':57762/320768,'training_target_shortfall':263006,'lineage_unique_decisions':106935,
        'new_PPO_updates':7,'unoptimized_tail_decisions':6807,'new_complete_BO3':366,'new_complete_games':944,
        'new_sampled_decisions':64622,'actual_project_unique_decisions':745627,'actual_project_PPO_updates':95,
        'full_recovery_acceptance':proof,'original_protocol':phase['protocol'],'early_stop_protocol':phase['early_stop_protocol'],
        'primary':main_result,'secondary':dev,'all_evaluation_result_counts':counts,'completed_independent_BO3':5650,
        'completed_strength_BO3':5600,'reliability_BO3':50,'reliability_errors_invalid_timeouts_fallbacks':0,
        'raw_used_in_TR12':len(phase['training_run_ids'])+len(phase['evaluation_run_ids']),
        'training_family_members':phase['training_run_ids'],'evaluation_runs':phase['evaluation_run_ids'],
        'training_process_analysis':ref(ROOT/'research/autonomy/TR12-process-analysis.json'),
        'historical_checkpoint_cadence':ref(ROOT/'research/autonomy/TR12-checkpoint-cadence-audit.json'),
        'strict600s_durable_publication_compliance_certified':False,'full_unattended_training_route_certified':False,
        'panel':ref(p/'panel-analysis.json'),'failure_review':ref(p/'failure-review.json'),
        'training_overlap_report':read_json(ROOT/'research/opponents/development_TR12_frozen.json')['training_overlap'],
        'native_seed_unexposed_no_paired_reproduction_claim':True,'no_sample_extension_or_final_pool_access':True,
        'learning_signal_passed':main_result['learning_signal_passed'],'promotion_eligible':False,'overall_research_success':False,
        'second_seed_final_pool_deployment_submission_not_satisfied':True,'no_further_training_or_hypothesis_authorized':True,
        'conclusions_supported':['Full state and unoptimized tail recover exactly at the last committed update.',
            'Actual unique training volume and original cost/failure evidence are preserved.',
            'Fixed completeBO3 primary contrast and descriptive frozen development contrasts are evaluated at the amended endpoint.'],
        'conclusions_not_supported':['Original320768 additional-decision target completion.',
            'Training-health metrics alone prove playing strength.',
            'Training-overlap opponents prove unseen-opponent generalization.',
            'Concurrent GitHub upload caused the archive slowdown.',
            'Automatic champion promotion or successful Kaggle submission.']}
    out=ROOT/'research/autonomy/TR12-result.json';assert not out.exists();atomic_json(out,report)
    row.update(report_path=out.relative_to(ROOT).as_posix(),report_sha256=sha256(out))
    ledger_path=ROOT/'research/autonomy/CURRENT_VOLUME.json'
    before_result=ROOT/'research/autonomy/volume-revisions/TR12-user-early-stop-20261029/CURRENT_VOLUME.before-result.json'
    assert not before_result.exists();before_result.write_bytes(ledger_path.read_bytes())
    family=next(f for f in ledger['families'] if f['hypothesis_id']=='TR12')
    family.update(scientific_status=classification,primary_learning_classification=primary_class,
                  training_stopped_by_user=True,original_training_target_complete=False,result=ref(out))
    ledger['at']=utcnow();atomic_json(ledger_path,ledger);s['scale_ledger']=ref(ledger_path)
    elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_FINAL_ANALYSIS','budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
    s.update(status='stopped_by_user',current_phase='TR12_EARLY_STOP_RECOVERY_AND_EVALUATION_COMPLETE',updated_at=utcnow(),
        TR12_result=ref(out),active_run_id=None,active_job=None,
        next_action='Preserve all evidence and recovery data; user ended training. No further training, hypothesis, promotion or submission in this scope.')
    atomic_json(sp,s)
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',{'at':utcnow(),'current_phase':s['current_phase'],
        'active_run_id':None,'TR12_result':ref(out),'scale_ledger':s['scale_ledger'],'budget_snapshot':s['budget_used'],
        'TR12_training_stopped_by_user':True,'TR12_original_training_target_complete':False,
        'platform_original_Goal_still_paused_incomplete':True,'next_action':s['next_action']})
    print({'report':ref(out),'primary':main_result,'primary_classification':primary_class,'promotion_eligible':False})
if __name__=='__main__':main()
