"""One bounded, serial controller for the unchanged four-model native experiment."""
from pathlib import Path
import math,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.freeze_PB2_main_scheme import ref

def main():
    began=time.monotonic();end=time.time()+36*3600
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';policy_path=ROOT/'research/autonomy/policy.json'
    s=read_json(sp);assert not s['active_job'] and not s['active_run_id']
    ph=s['forward_phases']['PB2'];assert ph['training_complete'] and ph['PPO_acceptance_complete']
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111'
    label=os.environ.get('PTCG_PB2_FINAL_EXECUTOR_CASE','final-finite-executor-001')
    assert label in ['final-finite-executor-001','final-finite-executor-002','final-finite-executor-003']
    if label!='final-finite-executor-001':
        assert ph.get('package_process_isolation_repair')
        parent_limit=float(os.environ.get('PTCG_PB2_PARENT_DEADLINE',read_json(base/'final-finite-executor-001/EXECUTION.json')['deadline_unix']))
        end=min(end,parent_limit)
    folder=base/label;folder.mkdir(exist_ok=False)
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'created':psutil.Process().create_time(),
       'deadline_unix':end,'scope':'Only frozen parent/BC/C/D 6800 native BO3, exact missing IDs and frozen inference; no new training or sample extension',
       'authority':ph['authority'],'protocol':ph['main_science_protocol'],'new_Goal_chat_agents_heartbeat':False})
    steps=[]
    def execute(operation,seconds):
        assert end-time.time()>seconds+120
        child=None;job=KillOnCloseJob();code=None
        try:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B','scripts/pb2_cpu_job.py',operation,'--seconds',str(seconds)],cwd=ROOT)
            job.assign(child.pid);code=child.wait(timeout=seconds+60)
        finally:job.close()
        steps.append({'at':utcnow(),'operation':operation,'seconds_max':seconds,'exit_code':code})
        atomic_json(folder/'PROGRESS.json',{'steps':steps})
        assert code==0,'Preserve original failed CPU case and all outcomes; diagnose before any new case'
    def capacity(role,seconds):
        state=read_json(sp);phase=state['forward_phases']['PB2'];policy=read_json(policy_path)
        assert not state['active_job'] and not state['active_run_id']
        remaining_roles=[]
        for r in ['parent','BC','C','D']:
            p=base/'final-native-v1'/r/'metrics.json'
            if not p.exists() or not read_json(p)['complete']:remaining_roles.append(r)
        need=math.ceil(1.3*len(remaining_roles))
        eval_cap=max(phase['raw_limits']['evaluation'],len(phase['evaluation_run_ids'])+need)
        raw_cap=max(policy['budget']['executed_research_experiments_max'],state['budget_used']['executed_research_experiments']+need+6)
        used=state['budget_used']['cpu_job_wall_hours'];phase_used=used-phase['baseline_budget_used']['cpu_job_wall_hours']
        # A new ticket reserves at most six hours. Measured actual preceding
        # jobs and the same fixed remaining cells justify only forward increases.
        phase_cpu=max(phase['CPU_hours_max'],math.ceil(phase_used+seconds/3600*1.3+.5))
        project_cpu=max(policy['budget']['cpu_job_wall_hours_max'],math.ceil(used+seconds/3600*1.3+12+.5))
        changes={'evaluation_cap':[phase['raw_limits']['evaluation'],eval_cap],
          'research_cap':[policy['budget']['executed_research_experiments_max'],raw_cap],
          'phase_CPU_hours':[phase['CPU_hours_max'],phase_cpu],'project_CPU_hours':[policy['budget']['cpu_job_wall_hours_max'],project_cpu]}
        if any(v[0]!=v[1] for v in changes.values()):
            receipt=folder/('AUTO-BUDGET-'+str(len(steps)).zfill(3)+'.json')
            atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],'remaining_frozen_roles':remaining_roles,
                'measured_phase_CPU_hours':phase_used,'next_bounded_job_seconds':seconds,'margin':.3,'changes':changes,
                'final8GPU12CPU6raw_and_fixed6800_unchanged':True})
            phase['budget_amendments'].append(ref(receipt));phase['raw_limits']['evaluation']=eval_cap;phase['CPU_hours_max']=phase_cpu
            policy['budget']['executed_research_experiments_max']=raw_cap;policy['budget']['cpu_job_wall_hours_max']=project_cpu
            atomic_json(policy_path,policy)
        phase.update(status='final_native_evaluation',final_native_next_candidate=role)
        state.update(status='running',current_phase='PB2_FROZEN_FINAL_NATIVE_EVALUATION',updated_at=utcnow())
        atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),current_phase=state['current_phase'],PB2=phase,
            budget_snapshot=state['budget_used'],current_finite_executor={'status':'running','active':True,'execution':ref(folder/'EXECUTION.json')},
            next_action='Complete only frozen6800native BO3, then frozen statistics and original500source offline diagnostics; no new training')
        atomic_json(lp,latest)
    try:
        for role in ['parent','BC','C','D']:
            for segment in range(2):
                path=base/'final-native-v1'/role/'metrics.json'
                if path.exists() and read_json(path)['complete']:break
                capacity(role,21600);execute('final_native',21600)
            assert read_json(base/'final-native-v1'/role/'metrics.json')['complete'],'Bounded native segments ended; all original outcomes retained'
        capacity('D',1800);execute('final_analysis',1800)
        atomic_json(folder/'NATIVE_COMPLETE_OFFLINE500_PENDING.json',{'at':utcnow(),'fixed_native_result_slots_returned':6800,
           'analysis':ref(base/'final-native-v1/analysis/FROZEN_NATIVE_COMPARISON_RESULTS.json'),
           'original500offline_not_yet_executed':True,'steps':steps,'no_new_training_or_champion_or_submission':True})
        ready=base/('OFFLINE500_DRIVER_READY_RECOVERY_003.json' if label.endswith('003') else 'OFFLINE500_DRIVER_READY_RECOVERY.json' if label.endswith('002') else 'OFFLINE500_DRIVER_READY.json')
        if ready.exists():
            hook=read_json(ready);entry=ROOT/hook['entry']['path']
            assert ref(entry)==hook['entry'] and hook['protocol']==read_json(sp)['forward_phases']['PB2']['main_science_protocol']
            job=KillOnCloseJob()
            try:
                child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B',str(entry)],cwd=ROOT,
                    env=dict(os.environ,PTCG_PB2_PARENT_DEADLINE=str(end)))
                job.assign(child.pid);code=child.wait(timeout=max(1,end-time.time()))
            finally:job.close()
            assert code==0,'Preserve offline case and diagnose original failure'
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'all_original_outcomes_and_fees_retained':True});raise

if __name__=='__main__':main()
