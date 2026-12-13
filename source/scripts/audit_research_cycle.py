"""Read-only evidence/accounting audit; writes reports, never launches jobs."""
import json
import sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow


def audit():
    state=read_json(ROOT/'research/autonomy/state.json');policy=read_json(ROOT/'research/autonomy/policy.json')
    if state.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
        raise RuntimeError('Wait for the current supervisor before the terminal-cycle audit')
    runs=[];seconds=Counter();kinds=Counter();eval_totals=Counter();holdout=[];recorded_attempts=set()
    for folder in sorted((ROOT/'runs').iterdir()):
        if not (folder/'experiment.json').exists():continue
        experiment=read_json(folder/'experiment.json');cfg=read_json(folder/'config.json')
        if sha256(folder/'config.json')!=experiment['config_sha256']:raise ValueError('Frozen config changed: '+folder.name)
        attempts=read_json(folder/'attempts.json') if (folder/'attempts.json').exists() else []
        for attempt in attempts:
            kind=attempt.get('compute_kind',experiment.get('compute_kind','cpu'))
            seconds[kind]+=attempt['seconds'];recorded_attempts.add((folder.name,attempt['attempt']))
        metrics=read_json(folder/'metrics.json') if (folder/'metrics.json').exists() else {}
        kind=cfg.get('job_kind','evaluation');kinds[kind]+=1
        record={'run_id':folder.name,'kind':experiment['kind'],'job_kind':kind,'complete':metrics.get('complete',False),
            'attempts':len(attempts),'wall_seconds':sum(a['seconds'] for a in attempts),
            'config_sha256':experiment['config_sha256'],'source_manifest_sha256':sha256(folder/'source-manifest.json')}
        if kind=='evaluation':
            rows=read_series(folder/'series.jsonl')
            counts=Counter(r['result'] for r in rows)
            normal=sum(r['statuses']==['DONE','DONE'] and r['result']!='error' for r in rows)
            record.update(series_result_rows=len(rows),normal_completed_bo3=normal,wins=counts['win'],draws=counts['draw'],losses=counts['loss'],errors=counts['error'],
                invalid_actions=sum(r['policy_invalid_count'] for r in rows),random_fallbacks=sum(r.get('internal_random_fallback_count',0) for r in rows))
            if len({r['series_id'] for r in rows})!=len(rows):raise ValueError('Duplicate complete-series IDs')
            if metrics.get('complete') and len(rows)!=cfg['series_count']:raise ValueError('False completion: '+folder.name)
            if metrics.get('series_count',len(rows))!=len(rows):raise ValueError('Stale summary: '+folder.name)
            eval_totals.update({'series_result_rows':len(rows),'normal_completed_bo3':normal,'error_rows':counts['error'],'invalid_actions':record['invalid_actions'],'random_fallbacks':record['random_fallbacks']})
            for cell in cfg.get('matchups',[cfg]):
                for side in ('candidate','reference'):
                    spec=cell.get(side)
                    if isinstance(spec,dict) and 'holdout' in spec.get('path','').replace('\\','/').split('/'):
                        holdout.append({'run':folder.name,'side':side,'spec':spec,'rows':len(rows)})
            if (folder/'panel-analysis.json').exists():
                panel=read_json(folder/'panel-analysis.json');record['classification']=panel.get('classification');record['contrast']=panel.get('contrast')
        runs.append(record)
    for charge in state.get('environment_compute_charges',[]):seconds[charge['kind']]+=charge['seconds']
    for recovery in state.get('recovery_accounting',[]):
        previous=recovery['previous'];key=(previous['run_id'],previous['attempt'])
        if key not in recorded_attempts:
            seconds[previous.get('compute_kind','cpu')]+=previous['limit_seconds'];recorded_attempts.add(key)
    account={kind:{'journal_and_environment_seconds':seconds[kind],
        'state_seconds':state['budget_used'][kind+'_job_wall_hours']*3600,
        'difference_seconds':state['budget_used'][kind+'_job_wall_hours']*3600-seconds[kind]} for kind in ('cpu','gpu')}
    anchor=read_json(ROOT/'research/opponents/release_anchor.json');folder=ROOT/anchor['spec']['path']
    changed=[name for name,expected in anchor['files'].items() if sha256(folder/name)!=expected]
    adapter_ok=sha256(ROOT/anchor['adapter_snapshot'])==anchor['adapter_sha256']
    final_pool=read_json(ROOT/state['final_holdout_manifest']);pool_changed=[]
    for opponent in final_pool['opponents']:
        for name,expected in opponent['files'].items():
            if sha256(ROOT/opponent['path']/name)!=expected:pool_changed.append(opponent['id']+'/'+name)
    # These checks are deliberately scoped. File existence is not equivalent
    # to a final strength gate, Linux validation or server-side submission.
    report={'at':utcnow(),'scope':'Frozen config/raw-row/accounting/champion/pool integrity and local evidence inventory; no new matches or final-gate certification',
        'policy_sha256':sha256(ROOT/'research/autonomy/policy.json'),'state_status':state['status'],'active_job':state.get('active_job'),
        'research_runs_recorded':sum(r['kind']=='research' for r in runs),'research_budget_counter':state['budget_used']['executed_research_experiments'],
        'job_kinds':dict(kinds),'evaluation_rows':dict(eval_totals),'budget_reconciliation':account,
        'champion':{'manifest':state['champion_manifest'],'run_id':state['champion_run_id'],'changed_files':changed,'saved_adapter_hash_matches':adapter_ok,
            'scope':'H002 corrected public baseline; no final performance claim'},
        'final_pool':{'opponents':len(final_pool['opponents']),'declared_lineages':final_pool['independent_public_lineages'],
            'changed_files':pool_changed,'evaluation_uses':holdout,'untouched_by_recorded_jobs':not holdout},
        'local_submission_ledger':state['submission_history'],'success_recorded':state['success'],
        'stopping':{'consecutive_without_promotion':state['consecutive_valid_runs_without_promotion'],
            'started_pivots':state.get('started_pivot_runs',0),'completed_pivots':state['completed_pivot_runs'],
            'allowed_pivots':policy['stopping']['additional_low_cost_pivot_experiments_max']},
        'runs':runs}
    report['integrity_passed']=not changed and adapter_ok and not pool_changed and all(abs(a['difference_seconds'])<1 for a in account.values())
    atomic_json(ROOT/'research/autonomy/cycle-audit.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='runs'}))
    return report


if __name__=='__main__':audit()
