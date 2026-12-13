"""Fixed endpoint-only accounting, evaluation binding and scientific closure."""
import argparse
import copy
from collections import Counter
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.volume_scope import AUTH,PARENT,BASE,TARGET
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job,close_hypothesis
from scripts.prepare_ppo_evaluation import bind_config

def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}

def engineering(s,c,path,seconds=1800):
    identity=c['hypothesis_id'];pr=ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
    assert not pr.exists() and not path.exists()
    c.update(project_path=str(ROOT),budget_hypothesis_id='TR12',forward_phase='TR12',TR12_authorization=AUTH,
        maximum_attempts=1,engineering_only=True,model_selection_forbidden=True)
    atomic_json(path,c);atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,
        'diagnostic':False,'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':seconds,
        'allowed_job_kinds':[c['job_kind']],'config_hashes':[canonical_hash(c)],'authority':AUTH})
    s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
    validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)

def register_audit(s):
    members=s['forward_phases']['TR12']['training_run_ids'];r=ROOT/'runs'/members[-1]
    assert read_json(r/'metrics.json')['complete']
    files=['research/autonomy/CURRENT_VOLUME.json',f'runs/{PARENT}/remote-results/training-updates.json']
    for rid in members:
        files.extend(f'runs/{rid}/{n}' for n in ['config.json','metrics.json','remote-job.json','remote-terminal.json'])
        files.extend(p.relative_to(ROOT).as_posix() for p in (ROOT/'runs'/rid/'online-archive'/rid/'acks').glob('*.json'))
    files.append(f'runs/{members[-1]}/remote-results/milestones/369941/manifest.json')
    c={'job_kind':'compact_audit','audit_variant':'volume_results','hypothesis_id':'TR12_ENDPOINT_ARCHIVE_AUDIT',
        'workers':1,'no_training_updates':True,'training_family_members':members,'training_run_id':members[-1],
        'ledger_path':'research/autonomy/CURRENT_VOLUME.json','input_evidence':{p:sha256(ROOT/p) for p in files}}
    engineering(s,c,ROOT/'configs/TR12/endpoint-audit.json')

def commit_audit(s,rid):
    task=s['research_stage']['engineering_tasks']['TR12_ENDPOINT_ARCHIVE_AUDIT'];assert task['run_ids']==[rid]
    r=ROOT/'runs'/rid;m=read_json(r/'metrics.json');assert m['complete']
    ledger=ROOT/'research/autonomy/CURRENT_VOLUME.json';assert sha256(ledger)==m['ledger_before']['sha256']
    path=ROOT/m['proposal']['path'];assert sha256(path)==m['proposal']['sha256']
    proposal=read_json(path);old=read_json(ledger);assert proposal['families'][:-1]==old['families']
    folder=ROOT/'research/autonomy/volume-revisions/TR12-new-actual-coverage-20261028';folder.mkdir(exist_ok=False)
    backup=folder/'CURRENT_VOLUME.before-TR12.json';backup.write_bytes(ledger.read_bytes())
    proposal.update(TR12_incremental_audit=ref(r/'metrics.json'),pre_TR12_ledger_preserved=ref(backup))
    atomic_json(ledger,proposal);s['scale_ledger']=ref(ledger)
    s.update(actual_project_unique_PPO_trained_decisions=proposal['actual_unique_training_decisions'],
        actual_project_PPO_updates=proposal['total_committed_PPO_updates'])
    task.update(status='completed',completed_at=utcnow(),result_evidence=ref(r/'metrics.json'))

def bind_evaluations(s):
    specpath=ROOT/'agents/learned/tr12-volume-320768/spec.json';endpoint=read_json(specpath)
    r=ROOT/'runs'/endpoint['training_run_id'];m=read_json(r/'metrics.json')
    assert m['complete'] and m['unique_PPO_trained_decisions']>=TARGET
    assert sha256(ROOT/endpoint['path']/'model.pt')==endpoint['model_sha256']==m['model_sha256']
    pr=read_json(ROOT/s['research_stage']['hypotheses']['TR12']['preregistration_path'])
    frozen=[]
    for template in pr['evaluation_templates']:
        path=ROOT/template['path'];assert sha256(path)==template['sha256']
        c=read_json(path)
        for cell in c['matchups']:
            if cell['candidate']=={'bind':'completed_TR12_endpoint_model_spec'}:cell['candidate']=copy.deepcopy(endpoint)
            elif 'bind' in cell['candidate']:raise ValueError('Unexpected endpoint placeholder')
            for name,digest in cell['reference'].get('files',{}).items():
                assert sha256(ROOT/cell['reference']['path']/name.replace('\\','/'))==digest
        c.update(training_run_id=r.name,endpoint_spec=ref(specpath),protocol=s['forward_phases']['TR12']['protocol'])
        dest=ROOT/'configs/TR12'/('primary.json' if c['series_count']==3200 else 'development.json')
        bind_config(s,'TR12',c,dest,'Only bind the complete fixed endpoint; all frozen seeds/counts/opponents/settings unchanged.')
        validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,True,False);frozen.append(c)
    smoke=copy.deepcopy(frozen[0]);smoke.update(hypothesis_id='TR12_SMOKE',series_count=50,policy_seed=2026302800,
        evaluation_stage='TR12_engineering_smoke',success_criteria='50BO3/25perseat zero error/invalid/timeout/fallback; score cannot select.')
    smoke['matchups']=[copy.deepcopy(next(c for c in frozen[0]['matchups'] if c['cell_id']=='endpoint-vs-ppo'))]
    smoke['matchups'][0]['series_count']=50
    engineering(s,smoke,ROOT/'configs/TR12/smoke.json')

def validate_evaluation(r,expected,count,seed):
    c=read_json(r/'config.json');m=read_json(r/'metrics.json');rows=read_series(r/'series.jsonl')
    assert c['evaluation_stage']==expected and c['series_count']==count and c['policy_seed']==seed and m['complete']
    assert len(rows)==count and {x['series_id'] for x in rows}==set(range(count))
    groups={}
    for cell in c['matchups']:
        group=[x for x in rows if x['cell_id']==cell['cell_id']];n=cell['series_count']
        assert len(group)==n and Counter(x['candidate_seat'] for x in group)=={0:n//2,1:n//2}
        if any(x['statuses']!=['DONE','DONE'] or x['result'] not in ['win','draw','loss'] or x['policy_invalid_count'] or x.get('internal_random_fallback_count',0) for x in group):
            raise ValueError('Incomplete or invalid BO3; preserve all results without sample extension')
        groups[cell['cell_id']]=[{'win':1.,'draw':.5,'loss':0.}[x['result']] for x in sorted(group,key=lambda x:x['series_id'])]
    assert not any(m[k] for k in ['errors','invalid_actions','timeouts','internal_random_fallbacks'])
    return c,rows,groups

def finalize(s,a):
    from ptcg_lab.volume_statistics import primary,secondary
    p=ROOT/'runs'/a.primary;d=ROOT/'runs'/a.development;sm=ROOT/'runs'/a.smoke;au=ROOT/'runs'/a.audit
    phase=s['forward_phases']['TR12'];assert p.name in phase['evaluation_run_ids'] and d.name in phase['evaluation_run_ids']
    pc,prows,pg=validate_evaluation(p,'TR12_primary_fixed_opponent',3200,2026102800)
    dc,drows,dg=validate_evaluation(d,'TR12_secondary_development',2400,2026202800)
    validate_evaluation(sm,'TR12_engineering_smoke',50,2026302800)
    assert pc['bootstrap_seed']==2026102801 and dc['bootstrap_seed']==2026102802
    opponents=[c['reference']['id'] for c in dc['matchups'][::3]]
    main=primary(pg);dev=secondary(dg,opponents);am=read_json(au/'metrics.json')
    assert am['complete'] and am['model_bitwise_matches_checkpoint'] and am['policy_gradient_health_passed']
    ledger=read_json(ROOT/'research/autonomy/CURRENT_VOLUME.json');assert ledger['TR12_incremental_audit']==ref(au/'metrics.json')
    classification='regressed' if main['ci95'][1]<0 else 'inconclusive'
    # Positive learning is reported separately; this diagnostic cannot confer promotion.
    panel={'at':utcnow(),'complete':True,'classification':classification,'promotion_eligible':False,
        'primary':main,'secondary':dev,'no_automatic_promotion':True,'primary_config':ref(p/'config.json'),
        'primary_series':ref(p/'series.jsonl'),'secondary_config':ref(d/'config.json'),'secondary_series':ref(d/'series.jsonl')}
    atomic_json(p/'panel-analysis.json',panel)
    cases=[]
    for cell in pc['matchups']:
        losses=sorted([x for x in prows if x['cell_id']==cell['cell_id'] and x['result']=='loss'],key=lambda x:x['series_id'])[:4]
        cases.extend({k:x.get(k) for k in ['cell_id','series_id','candidate_seat','result','games','statuses']} for x in losses)
    atomic_json(p/'failure-review.json',{'at':utcnow(),'selection':'First4losses perprimaryarm in seriesid order; public terminal summaries only.',
        'cases':cases,'no_causal_claim_or_hidden_state':True})
    protected={k:s[k] for k in ['champion_run_id','release_anchor_run_id','goal_id']}
    row=close_hypothesis(ROOT,read_json(ROOT/'research/autonomy/policy.json'),s,'TR12',p.name)
    assert not row['promotion_eligible'] and all(s[k]==v for k,v in protected.items())
    row.update(closed_no_reopen=True,learning_signal_passed=main['learning_signal_passed'])
    phase.update(status='complete',completed_at=utcnow(),actual_additional_unique_decisions=am['new_actual_unique_PPO_decisions'])
    s.update(status='ready',current_phase='TR12_COMPLETE_DIAGNOSTIC_LIMIT_REACHED')
    report={'at':utcnow(),'hypothesis':'TR12','current_diagnostic_complete':True,'classification':classification,
        'learning_signal_passed':main['learning_signal_passed'],'promotion_eligible':False,'overall_research_success':False,
        'new_actual_unique_PPO_decisions':am['new_actual_unique_PPO_decisions'],'parent_not_recounted':BASE,
        'actual_project_unique_PPO_decisions':ledger['actual_unique_training_decisions'],'training_family_members':phase['training_run_ids'],
        'primary':main,'secondary':dev,'completed_independent_BO3':5650,'raw_used':len(phase['training_run_ids'])+len(phase['evaluation_run_ids']),
        'audit':ref(au/'metrics.json'),'panel':ref(p/'panel-analysis.json'),'failure_review':ref(p/'failure-review.json'),
        'training_overlap_report':read_json(ROOT/'research/opponents/development_TR12_frozen.json')['training_overlap'],
        'second_seed_final_pool_deployment_and_submission_not_satisfied':True,'no_further_hypothesis_authorized':True}
    destination=ROOT/'research/autonomy/TR12-result.json';assert not destination.exists();atomic_json(destination,report)
    s['TR12_result']=ref(destination)

def main():
    start=time.perf_counter();p=argparse.ArgumentParser();p.add_argument('action',choices=['register-audit','commit-audit','bind-evaluations','finalize'])
    for name in ['audit','primary','development','smoke']:p.add_argument('--'+name)
    a=p.parse_args();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists();validate_no_unreconciled_remote(ROOT,s)
    if a.action=='register-audit':register_audit(s)
    elif a.action=='commit-audit':commit_audit(s,a.audit)
    elif a.action=='bind-evaluations':bind_evaluations(s)
    else:finalize(s,a)
    elapsed=time.perf_counter()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_'+a.action,'budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
    s['updated_at']=utcnow();atomic_json(sp,s)
    if a.action=='finalize':
        atomic_json(ROOT/'research/autonomy/latest-continuation.json',{'at':utcnow(),'current_phase':s['current_phase'],
            'active_run_id':None,'TR12_result':s['TR12_result'],'scale_ledger':s['scale_ledger'],'budget_snapshot':s['budget_used'],
            'platform_original_Goal_still_paused_incomplete':True,'next_action':'No further hypothesis authorized; preserve all experimental evidence.'})
    print({'completed_step':a.action,'CPU_seconds':elapsed})

if __name__=='__main__':main()
