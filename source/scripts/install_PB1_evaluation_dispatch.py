"""Route only PB1 CPU evaluation and retain its complete durable panel report."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def main():
    state=read_json(ROOT/'research/autonomy/state.json')
    if state.get('active_run_id') or state.get('active_job'):raise ValueError('Idle controller only')
    target=ROOT/'scripts/run_experiment.py'
    before=target.read_text(encoding='utf-8')
    old="        if config.get('forward_phase')=='NT1' and config.get('job_kind')=='evaluation':module='ptcg_lab.nt1_evaluate'"
    new=old+"\n        if config.get('forward_phase')=='PB1' and config.get('job_kind')=='evaluation':module='scripts.pb1_evaluate'"
    if before.count(old)!=1 or "module='scripts.pb1_evaluate'" in before:raise ValueError('Unexpected existing dispatch')
    site="""        metrics=summarize(rows)
        metrics['complete']=len(rows)==config['series_count']
        atomic_json(run/'metrics.json',metrics)"""
    replacement="""        if config.get('forward_phase')=='PB1':
            from scripts.pb1_evaluate import report,schedule
            records=schedule(config)
            metrics=report(config,rows,records)
            seed_path=run/'PB1-policy-seed-schedule.json'
            if seed_path.exists():
                if read_json(seed_path)!=records:raise ValueError('PB1 durable seed schedule changed')
                metrics['seed_schedule_sha256']=sha256(seed_path)
        else:
            metrics=summarize(rows)
            metrics['complete']=len(rows)==config['series_count']
        atomic_json(run/'metrics.json',metrics)"""
    if before.count(site)!=1:raise ValueError('Unexpected result collection site')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/evaluation-forward-dispatch'
    folder.mkdir(exist_ok=False)
    (folder/'run_experiment.before.py').write_bytes(target.read_bytes())
    after=before.replace(old,new,1).replace(site,replacement,1)
    import ast
    ast.parse(after)
    target.write_text(after,encoding='utf-8')
    atomic_json(folder/'INSTALLED.json',{'at':utcnow(),'complete':True,'before_sha256':sha256(folder/'run_experiment.before.py'),
        'after_sha256':sha256(target),'PB1_only_CPU_evaluation_dispatch':'scripts.pb1_evaluate',
        'all_complete_durable_rows_and_reliability_seed_cell_report_preserved':True,
        'GPU_runtime_or_scientific_math_sources_changed':False,'no_job_started':True,
        'first_actual_native_case_still_required':True})
    print({'installed':True,'PB1_only':True,'GPU_runtime_changed':False})


if __name__=='__main__':main()
