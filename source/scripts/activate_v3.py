"""One-time, fail-closed activation of the explicitly authorized v3 stage."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def main():
    proposal = read_json(ROOT/'research/proposals/transformer_rl_v3/policy.proposed.json')
    state_path = ROOT/'research/autonomy/state.json'
    old = read_json(state_path)
    if old.get('research_stage'):
        raise RuntimeError('Activation already exists; reconcile transaction instead of repeating')
    for name, expected in proposal['activation']['protected_file_hashes'].items():
        if sha256(ROOT/name) != expected:
            raise RuntimeError('Concurrent base change: '+name)
    if old.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
        raise RuntimeError('Existing supervisor/job needs reconciliation')
    inspected=[]
    parent=psutil.Process().parent()
    launcher_pid=None
    if parent and Path(parent.exe()).resolve()==(ROOT/'.venv/Scripts/python.exe').resolve() and parent.cmdline()[1:]==psutil.Process().cmdline()[1:]:
        launcher_pid=parent.pid  # Windows venv redirector belonging to this audit.
        inspected.append({'pid':parent.pid,'created':parent.create_time(),'role':'own_verified_venv_launcher'})
    for p in psutil.process_iter(['pid','name','cmdline','create_time']):
        if 'python' not in (p.info['name'] or '').lower() or p.pid in (os.getpid(),launcher_pid):
            continue
        argv=p.info['cmdline']
        if argv is None:
            raise RuntimeError('Cannot establish identity of Python process')
        if any(str(ROOT).lower() in a.lower() for a in argv):
            raise RuntimeError('Project Python task still running')
        inspected.append({'pid':p.pid,'name':p.info['name'],'created':p.info['create_time'],'project_task':False})
    cycle='transformer-rl-v3-'+utcnow().replace(':','').replace('-','')[:15]
    folder=ROOT/'research/autonomy/activations'/cycle
    folder.mkdir(parents=True,exist_ok=False)
    archived={}
    for name in list(proposal['activation']['protected_file_hashes'])+[
        'research/autonomy/CYCLE_REPORT_2026-10-23.md','research/autonomy/cycle-audit.json',
        'research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json']:
        dst=folder/'before'/name;dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/name,dst);archived[name]=sha256(dst)
    legacy_runner=ROOT/'runs'/old['last_run_id']/'source/scripts/run_experiment.py'
    shutil.copy2(legacy_runner,folder/'legacy-run_experiment.py')
    authorization={
        'at':utcnow(),'source':'explicit human message in current chat',
        'instruction':'Start Transformer autonomous RL v3 now; activate Section 11 then current-chat Goal; TR00 first; automatic qualified Kaggle submission.',
        'new_hypotheses_max':12,'new_raw_research_runs_max':30,
        'global_raw_runs_max':40,'global_gpu_hours_max':60,'global_cpu_hours_max':60,
        'prospective_plateau':'4 completed valid hypotheses without promotion, then at most 2 diagnostic hypotheses',
        'preserve_all_prior_costs_runs_counters_and_stop_decisions':True,
        'no_heartbeat_no_new_chat_no_subagents':True}
    atomic_json(folder/'authorization.json',authorization)
    result=subprocess.run([sys.executable,'-B','-m','unittest','tests.test_stage_control','tests.test_supervisor','-v'],
        cwd=ROOT,capture_output=True,text=True)
    (folder/'supervisor-tests.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    if result.returncode:
        raise RuntimeError('Supervisor boundary validation failed; policy/state unchanged')
    policy=copy.deepcopy(proposal)
    policy.update(status='active',policy_version='2026-10-23-v3-transformer-rl-runtime')
    policy['activation'].update(executable=True,cycle_id=cycle,authorized_at=authorization['at'])
    state=copy.deepcopy(old)
    legacy={k:copy.deepcopy(old[k]) for k in ('status','goal_id','goal_status','blocker','user_stop','goal_blocked_audit','pending_user_decision') if k in old}
    state.setdefault('historical_cycles',[]).append({'archived_at':utcnow(),'archive':str((folder/'before').relative_to(ROOT)).replace('\\','/'),
        'stop_decision':legacy,'budget_used':copy.deepcopy(old['budget_used']),
        'consecutive_valid_runs_without_promotion':old['consecutive_valid_runs_without_promotion'],
        'started_pivot_runs':old['started_pivot_runs'],'completed_pivot_runs':old['completed_pivot_runs']})
    receipt_path=str((folder/'receipt.json').relative_to(ROOT)).replace('\\','/')
    state['research_stage']={'cycle_id':cycle,'status':'active','activation_receipt':receipt_path,
        'baseline_raw_runs':old['budget_used']['executed_research_experiments'],'baseline_budget_used':copy.deepcopy(old['budget_used']),
        'regular_raw_runs':0,'final_raw_runs':0,'completed_valid_hypotheses':0,
        'consecutive_valid_hypotheses_without_promotion':0,'diagnostic_hypotheses_started':0,
        'diagnostic_hypotheses_completed':0,'hypotheses':{},'engineering_tasks':{},'events':[
            {'at':utcnow(),'event':'explicit_new_bounded_stage_authorized','authorization':'authorization.json'}]}
    state.update(status='activating',current_phase='TR00',goal_id=None,goal_status='awaiting_current_chat_goal',
        active_job=None,active_run_id=None,success=False,updated_at=utcnow(),
        last_completed_action='v3 supervisor boundaries passed; activation transaction preparing',
        next_action='Create current-chat Goal then TR00 full actor parity, blindness, conditional policy, trajectories and recovery')
    # Keep the exact legacy fields and histories; mark their scope explicitly.
    state['legacy_stop_fields_scope']='blocker, user_stop, goal_blocked_audit and pending_user_decision describe archived v2; new explicit authorization recorded in research_stage'
    receipt={'status':'preparing','cycle_id':cycle,'at':utcnow(),'before_sha256':archived,
        'authorization_sha256':sha256(folder/'authorization.json'),'legacy_supervisor_sha256':sha256(folder/'legacy-run_experiment.py'),
        'boundary_tests':{'command':'python -B -m unittest tests.test_stage_control tests.test_supervisor -v','exit_code':result.returncode,
            'log':'supervisor-tests.log','sha256':sha256(folder/'supervisor-tests.log')},
        'preflight':{'project_jobs':[],'other_python_processes':inspected,'current_chat_goal_before':None},
        'implementation_sha256':{p:sha256(ROOT/p) for p in ['scripts/run_experiment.py','ptcg_lab/stage_control.py','tests/test_stage_control.py','scripts/activate_v3.py']}}
    atomic_json(folder/'receipt.json',receipt)
    atomic_json(state_path,state)
    atomic_json(ROOT/'research/autonomy/policy.json',policy)
    note='> v3 已由用户明确启动。当前执行协议为 `research/proposals/transformer_rl_v3/PLAN.md`；数值以 `research/autonomy/policy.json` 为准，先读 state 恢复 TR00/后续阶段。旧周期的费用、run、停止计数和停止决定保留；新阶段仅使用 research_stage 前向假设计数。\n\n'
    for name in ('AGENTS.md','research/AUTONOMOUS_RESEARCH.md','research/START_AUTONOMOUS.md'):
        path=ROOT/name; path.write_text(note+path.read_text(encoding='utf-8'),encoding='utf-8')
    state.update(status='running',updated_at=utcnow(),last_completed_action='v3 activation complete; TR00 next')
    state['research_stage']['events'].append({'at':utcnow(),'event':'activation_complete','receipt':receipt_path})
    atomic_json(state_path,state)
    for key in ('budget_used','completed_research_runs','completed_engineering_runs','consecutive_valid_runs_without_promotion','started_pivot_runs','completed_pivot_runs','release_anchor_run_id','champion_run_id','final_holdout_manifest'):
        assert state[key]==old[key],key
    for name in ('research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json'):
        assert sha256(ROOT/name)==archived[name]
    receipt.update(status='complete',completed_at=utcnow(),policy_sha256=sha256(ROOT/'research/autonomy/policy.json'),
        activated_state_sha256=sha256(state_path),history_and_budget_preservation='passed')
    atomic_json(folder/'receipt.json',receipt)  # Last write opens the guarded runner.
    print(json.dumps({'cycle_id':cycle,'receipt':receipt_path,'boundary_tests_passed':True,'old_raw_runs':10,'old_streak':7,'old_pivots':2}))


if __name__=='__main__':main()
