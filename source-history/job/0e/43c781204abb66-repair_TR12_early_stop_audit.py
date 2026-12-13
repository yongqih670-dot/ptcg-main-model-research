"""One bounded repair for the proven missing local metadata alias; no retry reset."""
import sys,time
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.TR12_acceptance_steps import engineering,ref

def main():
    start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    oldids=s['research_stage']['engineering_tasks']['TR12_EARLY_STOP_FULL_STATE']['run_ids'];assert len(oldids)==1
    old=ROOT/'runs'/oldids[0];a=read_json(old/'attempts.json');assert len(a)==1 and a[0]['status']=='failed'
    err=(old/'stderr-01.log').read_bytes();assert b'FileNotFoundError' in err and b'prior_segment=read_json' in err
    experiment=read_json(old/'experiment.json');deadline=datetime.fromisoformat(experiment['created_at']).timestamp()+1800
    assert time.time()<deadline-120
    cfg=read_json(old/'config.json');cfg.update(hypothesis_id='TR12_EARLY_STOP_FULL_STATE_REPAIR_001',
        original_audit_deadline_unix=deadline,repair_of=old.name,
        original_failed_seconds=a[0]['seconds'],combined_audit_seconds_cap=1800,
        repair_reason='Segment001 metadata was retained in its verified cold-recovery archive, not the absent remote-results alias. Read that hash-bound authoritative report/source; preserve all original failure costs.')
    cp=ROOT/'configs/TR12/early-stop-full-state-repair-001.json';engineering(s,cfg,cp,seconds=1800-a[0]['seconds'])
    rp=ROOT/'research/autonomy/engineering/TR12-early-stop-audit-repair-001.json'
    atomic_json(rp,{'at':utcnow(),'original_attempts':ref(old/'attempts.json'),'original_stderr':ref(old/'stderr-01.log'),
        'root_cause':cfg['repair_reason'],'original_deadline_unix':deadline,'requested_repair_seconds':1800-a[0]['seconds'],
        'first_failure_and_cost_retained':True,'no_scientific_updates':True,'repair_config':ref(cp)})
    elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_AUDIT_REPAIR_REGISTRATION','budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'evidence':ref(rp)})
    atomic_json(sp,s);print({'config':str(cp),'remaining_original_seconds':1800-a[0]['seconds'],'original_deadline_unix':deadline})
if __name__=='__main__':main()
