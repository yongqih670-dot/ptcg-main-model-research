"""One bounded repair for the proven missing local metadata alias; no retry reset."""
import argparse,sys,time
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.TR12_acceptance_steps import engineering,ref

def main():
    start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    parser=argparse.ArgumentParser();parser.add_argument('--index',type=int,choices=[1,2],default=1);args=parser.parse_args()
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    oldids=s['research_stage']['engineering_tasks']['TR12_EARLY_STOP_FULL_STATE']['run_ids'];assert len(oldids)==1
    old=ROOT/'runs'/oldids[0];a=read_json(old/'attempts.json');assert len(a)==1 and a[0]['status']=='failed'
    err=(old/'stderr-01.log').read_bytes();assert b'FileNotFoundError' in err and b'prior_segment=read_json' in err
    experiment=read_json(old/'experiment.json');deadline=datetime.fromisoformat(experiment['created_at']).timestamp()+1800
    assert time.time()<deadline-120
    prior_seconds=a[0]['seconds']
    reason='Segment001 metadata was retained in its verified cold-recovery archive, not the absent remote-results alias. Read that hash-bound authoritative report/source; preserve all original failure costs.'
    if args.index==2:
        previous=s['research_stage']['engineering_tasks']['TR12_EARLY_STOP_FULL_STATE_REPAIR_001']['run_ids'];assert len(previous)==1
        failed=ROOT/'runs'/previous[0];fa=read_json(failed/'attempts.json');assert len(fa)==1 and fa[0]['status']=='failed'
        assert b"decision['policy_version']==15" in (failed/'stderr-01.log').read_bytes()
        prior_seconds+=fa[0]['seconds']
        reason='The actual serialized policy_version is string15, already accepted by the production int conversion. Use the same strict numeric comparison; full model/optimizer/RNG/journal checks preceding it passed. No input or scientific state change.'
    cfg=read_json(old/'config.json');cfg.update(hypothesis_id=f'TR12_EARLY_STOP_FULL_STATE_REPAIR_{args.index:03d}',
        original_audit_deadline_unix=deadline,repair_of=old.name,
        original_failed_seconds=prior_seconds,combined_audit_seconds_cap=1800,repair_reason=reason)
    cp=ROOT/f'configs/TR12/early-stop-full-state-repair-{args.index:03d}.json';engineering(s,cfg,cp,seconds=1800-prior_seconds)
    rp=ROOT/f'research/autonomy/engineering/TR12-early-stop-audit-repair-{args.index:03d}.json'
    atomic_json(rp,{'at':utcnow(),'original_attempts':ref(old/'attempts.json'),'original_stderr':ref(old/'stderr-01.log'),
        'root_cause':cfg['repair_reason'],'original_deadline_unix':deadline,'requested_repair_seconds':1800-prior_seconds,
        'first_failure_and_cost_retained':True,'no_scientific_updates':True,'repair_config':ref(cp)})
    elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_AUDIT_REPAIR_REGISTRATION','budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'evidence':ref(rp)})
    atomic_json(sp,s);print({'config':str(cp),'remaining_original_seconds':1800-prior_seconds,'original_deadline_unix':deadline})
if __name__=='__main__':main()
