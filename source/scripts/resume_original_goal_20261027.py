"""Record the explicit human resume without changing budgets or old stops."""
import copy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or s.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():
    raise RuntimeError('Reconcile active job before resume')
validate_no_unreconciled_remote(ROOT,s)
if s.get('status')!='stopped_by_user' or not s.get('current_user_pause'):
    raise RuntimeError('Resume requires the current recorded human pause')
before=copy.deepcopy(s)
record={'at':utcnow(),'user_request':'按照原目标继续推进实验',
        'resumed_pause_at':s['current_user_pause']['at'],
        'goal_id':s['goal_id'],'platform_status_observed':'paused',
        'platform_resume_API_available':False,'same_controller':True,
        'no_budget_attempt_or_scientific_stop_reset':True}
s.setdefault('user_resume_history',[]).append(record)
s['last_user_pause']=copy.deepcopy(s['current_user_pause'])
s['current_user_pause']=None
s.update(status='running',updated_at=utcnow(),
         next_action='Resume original diagnostic phase under unchanged budget and final reserves; preregister a distinct causal diagnostic before training.')
for key in ['budget_used','research_stage','user_stop','blocker','champion_run_id','release_anchor_run_id']:
    if s.get(key)!=before.get(key):raise ValueError('Historical protected field changed: '+key)
atomic_json(ROOT/'research/autonomy/authorizations/resume-original-goal-20261027.json',record)
atomic_json(sp,s)
c=read_json(ROOT/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(),project_status='running',current_user_pause=None,
         platform_pause_requested=False,goal_status_observed='paused',
         platform_resume_API_available=False,user_resume=record,
         next_action=s['next_action'])
atomic_json(ROOT/'research/autonomy/latest-continuation.json',c)
print(record)
