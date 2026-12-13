"""Generate reviewable patches against pinned bytes; never edits production."""
from pathlib import Path
import ast,difflib,json,sys,time
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import atomic_json,full_hash

def function(source,name):
    node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name)
    return ast.get_source_segment(source,node)

def main():
    base=V2/'baseline/ptcg_lab/server_trial.py';before=base.read_text(encoding='utf-8')
    if full_hash(ROOT/'ptcg_lab/server_trial.py')[0]!=full_hash(base)[0]:raise ValueError('Production drift; rebase explicitly')
    old="phases={'checkpointed_for_control','checkpointed_at_soft_deadline'";assert before.count(old)==1
    after=before.replace(old,"phases={'checkpointed_archive_backpressure','checkpointed_for_control','checkpointed_at_soft_deadline'")
    old="    if failure:raise failure\n";assert after.count(old)==1
    after=after.replace(old,"""    if failure:
        # Preserve evidence without turning an unreconciled job into success.
        atomic_json(output/'terminal-reconciliation-failure.json',{
            'at':utcnow(),'controlled_outcome':'unreconciled',
            'error':type(failure).__name__+': '+str(failure),
            'no_relaunch':True,'same_remote_job_requires_reconciliation':True})
        raise failure
""")
    target=V2/'patches/ptcg_lab/server_trial.py';target.parent.mkdir(parents=True,exist_ok=True);target.write_text(after,encoding='utf-8')
    diff=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/ptcg_lab/server_trial.py',tofile='b/ptcg_lab/server_trial.py'))
    (V2/'patches/P0-server-trial.diff').write_text(diff,encoding='utf-8')
    original={};candidate={};exec(function(before,'trial_outcome'),original);exec(function(after,'trial_outcome'),candidate)
    actual=ROOT/'runs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/remote-results/trial-metrics.json'
    metrics=json.loads(actual.read_text(encoding='utf-8'));props=dict(LoadState='loaded',Result='success',ExecMainStatus='0',ControlGroup='')
    assert metrics['last_training_progress']['stage']=='checkpointed_archive_backpressure'
    old_rejected=False
    try:original['trial_outcome']('derived_scientific',metrics,props)
    except RuntimeError:old_rejected=True
    assert old_rejected and candidate['trial_outcome']('derived_scientific',metrics,props)=='checkpointed'
    for field,value in [('ExecMainStatus','1'),('ControlGroup','still-active')]:
        try:candidate['trial_outcome']('derived_scientific',metrics,{**props,field:value})
        except RuntimeError:pass
        else:raise ValueError('P0 weakened terminal checks')
    atomic_json(V2/'reports/P0-real-terminal-regression.json',dict(passed=True,baseline_rejects_actual_backpressure=True,
        candidate_classifies_checkpointed=True,nonzero_exit_and_active_unit_still_rejected=True,
        metrics_path=str(actual.relative_to(ROOT)),metrics_sha256=full_hash(actual)[0],
        production_source_unchanged=full_hash(ROOT/'ptcg_lab/server_trial.py')[0]==full_hash(base)[0],
        patched_source_sha256=full_hash(target)[0],at=time.time()))
    print('P0: actual TR12 archived terminal regression passed; production unchanged')
if __name__=='__main__':main()
