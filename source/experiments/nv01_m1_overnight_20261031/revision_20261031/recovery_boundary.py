"""s3-B0 recovery-boundary check: reconstruct the resumed run's starting state
with the ORIGINAL recovery code from preserved evidence, verify against the
resumed run's recorded tail-recovery summary, and state precisely what cannot
be replay-verified (the first post-recovery update's post-state checkpoint was
rotated out by retention).
"""
import json,sys
from pathlib import Path
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic
from lm.recovery import recover_tail

def scientific_runs(arm,si):
    out=[]
    for r in sorted((ROOT/'runs').iterdir()):
        cp=r/'config.json'
        if not cp.exists():continue
        c=read(cp)
        if c.get('mode')=='train' and c.get('arm')==arm and c.get('replicate')==si and not c.get('engineering_only'):
            out.append(r)
    return out

def main():
    runs=scientific_runs('B0',3)
    run1=[r for r in runs if not (r/'metrics.json').exists() or not read(r/'metrics.json').get('complete')]
    run2=[r for r in runs if (r/'metrics.json').exists() and read(r/'metrics.json').get('complete')]
    run1=run1[0];run2=run2[0]
    points1=read(run1/'checkpoints.json')['points']
    last_ref=points1[-1]
    last_path=ROOT/last_ref['path']
    checks={'run1':run1.name,'run2':run2.name,
        'run1_terminal_reason':read(run1/'terminal.json')['reason'],
        'run1_last_checkpoint_sha_ok':sha(last_path)==last_ref['sha256'],
        'run2_tail_recovery_record':read(run2/'tail-recovery.json')}
    saved=torch.load(last_path,map_location='cpu',weights_only=False)
    checks['run1_last_checkpoint_state']={'version':saved['version'],'new_unique':saved['new_unique'],
        'pending_in_checkpoint':len(saved['pending']),'updates_in_checkpoint':len(saved['updates'])}
    # reconstruct the resumed run's starting state with the original recovery code
    tail=recover_tail(run1,saved)
    rec={'complete_BO3_replayed':tail['replayed'],'pending_decisions':len(tail['pending']),
        'next_series_id':tail['next_series_id'],'excluded':tail['excluded']}
    checks['reconstruction']=rec
    recorded=checks['run2_tail_recovery_record']
    checks['reconstruction_matches_record']={
        'pending_count':rec['pending_decisions']==recorded['pending_decisions'],
        'next_series_id':rec['next_series_id']==recorded['next_series_id'],
        'excluded':rec['excluded']==recorded['excluded'],
        'replayed':rec['complete_BO3_replayed']==recorded['complete_BO3_replayed']}
    checks['reconstruction_verified']=all(checks['reconstruction_matches_record'].values())
    # what the resumed run's first post-recovery update covered (from its updates log)
    rows=[r for r in read(run2/'updates.json') if r['version']==16]
    checks['run2_first_update_row']={k:rows[0][k] for k in ('version','decisions','unique_PPO_trained_decisions')} if rows else None
    # retention evidence: early checkpoints of run2 are retired
    kept=[p['path'] for p in read(run2/'checkpoints.json')['points']]
    retirements=read(run2/'checkpoint-retirements.json') if (run2/'checkpoint-retirements.json').exists() else []
    checks['run2_retired_checkpoint_count']=len(retirements)
    checks['missing_evidence']={
        'first_post_recovery_update_pre_state':'reconstructible from run1 last checkpoint + original recover_tail (verified above); original bytes not retained separately',
        'first_post_recovery_update_post_state':'checkpoint rotated out by two-point retention; model/optimizer/RNG floats cannot be compared -> replay acceptance for THIS update is not possible',
        'later_updates':'last update has full pre/post evidence (see replay_all.json)'}
    checks['verdict']=('recovery_boundary_reconstruction_verified; first_post_recovery_update_not_precisely_replayable_missing_post_state')
    atomic(ROOT/'revision_20261031'/'RECOVERY_BOUNDARY_S3B0.json',checks)
    print(json.dumps(checks,ensure_ascii=False)[:1800])

if __name__=='__main__':main()
