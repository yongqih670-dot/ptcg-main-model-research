"""One finite serial controller for the authorized TR12 endpoint and evaluations.

Every heavy operation still uses run_experiment's original lock, accounting,
identity checks, full snapshots and hard deadlines. No autonomous new hypothesis.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import psutil
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.volume_scope import AUTH,PARENT,BASE,TARGET

def main():
    p=argparse.ArgumentParser();p.add_argument('--initial-audit',required=True);a=p.parse_args()
    sp=ROOT/'research/autonomy/state.json';initial=read_json(sp)
    assert not initial.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    phase=initial['forward_phases']['TR12'];assert not phase['training_run_ids'] and phase['status']=='preparing'
    validate_no_unreconciled_remote(ROOT,initial)
    acceptance=initial['shared_server_safety']['TR12_volume_actual_acceptance']
    assert sha256(ROOT/acceptance['path'])==acceptance['sha256'] and read_json(ROOT/acceptance['path'])['parent_acceptance_passed']
    planpath=ROOT/'research/autonomy/engineering/TR12-fixed-completion-pipeline.json';logpath=planpath.with_suffix('.log')
    sources=sorted([*ROOT.glob('ptcg_lab/*.py'),*ROOT.glob('scripts/*.py'),ROOT/'research/autonomy/policy.json',
        ROOT/'configs/training/tr12_volume_320768.json',ROOT/'configs/evaluation/tr12_primary_template.json',
        ROOT/'configs/evaluation/tr12_development_template.json',ROOT/'research/opponents/development_TR12_frozen.json'])
    frozen={x.relative_to(ROOT).as_posix():sha256(x) for x in sources}
    plan={'at':utcnow(),'status':'starting','authority':AUTH,'process':{'pid':os.getpid(),'created':psutil.Process().create_time()},
        'sources':frozen,'steps':[],'training_runs':[],'evaluation_runs':[],
        'canonical_runner_only':True,'no_new_hypothesis_Goal_chat_agents_or_heartbeat':True,
        'maximum_training_raw':16,'maximum_evaluation_raw':4,'actual_unique_endpoint':TARGET,
        'nonactionable_state_quiet':True,'completion_report':'research/autonomy/TR12-result.json'}
    with planpath.open('x',encoding='utf-8') as f:json.dump(plan,f,indent=2)
    def save(status):plan.update(at=utcnow(),status=status);atomic_json(planpath,plan)
    def verify():
        if any(sha256(ROOT/n)!=h for n,h in frozen.items()):raise RuntimeError('Frozen pipeline source/policy changed; reconciliation required')
    def idle():
        s=read_json(sp)
        if s.get('active_job') or s.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():raise RuntimeError('Another heavy job is active')
        validate_no_unreconciled_remote(ROOT,s);return s
    def command(args,timeout):
        verify();entry={'at':utcnow(),'command':[sys.executable,'-B',*args]};plan['steps'].append(entry);save('executing')
        cpu_before=read_json(sp)['budget_used']['cpu_job_wall_hours']
        start=time.monotonic()
        with logpath.open('a',encoding='utf-8') as f:
            f.write('\n'+utcnow()+' '+repr(entry['command'])+'\n');f.flush()
            proc=subprocess.Popen(entry['command'],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            entry['process']={'pid':proc.pid,'created':psutil.Process(proc.pid).create_time()};save('executing')
            # The canonical runner enforces the actual process/service deadline.
            # This supervisory timeout never relaunches or kills an unverified job.
            code=proc.wait(timeout=timeout)
        entry.update(seconds=time.monotonic()-start,exit_code=code);save('executing')
        if args[0]!='scripts/run_experiment.py':
            s=idle();charged=(s['budget_used']['cpu_job_wall_hours']-cpu_before)*3600
            extra=max(0,entry['seconds']-charged);s['budget_used']['cpu_job_wall_hours']+=extra/3600
            s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_FIXED_HELPER_WALL_ACCOUNTING',
                'budget_hypothesis_id':'TR12','command':args,'CPU_extra_seconds':extra,'already_charged_seconds':charged})
            atomic_json(sp,s)
        if code:raise RuntimeError('Fixed command failed; original fees, raw and full-state evidence retained')
    def controlled(cfg,label,seconds,research=False,training=False):
        before=idle();args=['scripts/run_experiment.py','--config',cfg,'--label',label,'--wall-seconds',str(seconds)]
        if research:args.append('--research')
        command(args,seconds+1800);after=idle();rid=after['last_run_id']
        if rid==before.get('last_run_id'):raise RuntimeError('No new controlled run')
        r=ROOT/'runs'/rid
        if canonical_hash(read_json(r/'config.json'))!=canonical_hash(read_json(ROOT/cfg)):raise RuntimeError('Run configuration mismatch')
        attempts=read_json(r/'attempts.json');m=read_json(r/'metrics.json')
        if attempts[-1]['status'] not in ('completed','checkpointed') or attempts[-1]['exit_code']!=0:raise RuntimeError('Controlled job did not exit cleanly')
        if not training and not m.get('complete'):raise RuntimeError('Fixed acceptance incomplete; preserve sample count')
        plan.setdefault('training_runs' if training else 'other_runs',[]).append(rid);save('between_jobs')
        return rid,m
    try:
        audit=a.initial_audit
        for segment in range(1,17):
            command(['scripts/prepare_TR12_segment.py','--audit',audit],300)
            cfg=f'configs/TR12/segment-{segment:03d}.json'
            command(['scripts/preflight_TR12_control_frame.py','--config',cfg],300)
            rid,m=controlled(cfg,f'tr12-volume-segment-{segment:03d}',28800,True,True)
            if m.get('complete'):
                assert m['unique_PPO_trained_decisions']>=TARGET;break
            progress=m['last_training_progress'];source_count=read_json(ROOT/read_json(ROOT/cfg)['source_state_audit']['path'])['actual_unique_PPO_decisions']
            if progress.get('control_stop_reason')=='two_consecutive_zero_coverage_updates':raise RuntimeError('Scientific zero-coverage stop must be reviewed')
            if progress.get('unique_PPO_trained_decisions',0)<=source_count:raise RuntimeError('Zero-progress segment requires bounded startup/root-cause review; cannot spend a new raw blindly')
            command(['scripts/prepare_TR12_source_audit.py','--source',rid],300)
            s=idle();keys=[k for k in s['research_stage']['engineering_tasks'] if k.startswith('TR12_SOURCE_AUDIT_')]
            index=len(keys)
            audit,am=controlled(f'configs/TR12/source-audit-{index:03d}.json',f'tr12-full-source-{segment:03d}',1800)
        else:raise RuntimeError('Training raw ceiling reached before frozen endpoint')
        command(['scripts/TR12_acceptance_steps.py','register-audit'],300)
        result_audit,am=controlled('configs/TR12/endpoint-audit.json','tr12-full-archive-new-only-volume',1800)
        command(['scripts/TR12_acceptance_steps.py','commit-audit','--audit',result_audit],300)
        if not am['policy_gradient_health_passed']:raise RuntimeError('Actual policy gradient health failed; do not claim learning')
        command(['scripts/export_rl_agent.py','--run',rid,'--name','tr12-volume-320768'],300)
        command(['scripts/TR12_acceptance_steps.py','bind-evaluations'],300)
        smoke,sm=controlled('configs/TR12/smoke.json','tr12-fixed-50BO3-smoke',1800)
        if any(sm[k] for k in ['errors','invalid_actions','timeouts','internal_random_fallbacks']):raise RuntimeError('Reliability smoke failed')
        primary,pm=controlled('configs/TR12/primary.json','tr12-fixed-3200BO3-primary',21600,True)
        development,dm=controlled('configs/TR12/development.json','tr12-fixed-2400BO3-development',21600,True)
        command(['scripts/TR12_acceptance_steps.py','finalize','--audit',result_audit,'--smoke',smoke,
            '--primary',primary,'--development',development],1800)
        save('complete');print({'complete':True,'report':plan['completion_report']},flush=True)
    except BaseException as error:
        plan['failure']={'at':utcnow(),'type':type(error).__name__,'message':str(error),
            'no_blind_restart_or_duplicate_training_or_sample_extension':True}
        save('needs_reconciliation');raise

if __name__=='__main__':main()
