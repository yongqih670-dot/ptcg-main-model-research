"""Dispatch the fixed census and native pairing after source closure."""
import argparse
import json
from math import ceil
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_attack_continuity_control import STUDY,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK

WORKER='scripts/hs4_attack_continuity_worker.py'
EXTRA='scripts/hs4_attack_continuity_extra_source.py'
RUNTIME=(WORKER,'ptcg_lab/hs4_attack_continuity.py','ptcg_lab/hs4_attack_continuity_events.py',
         'ptcg_lab/hs4_attack_damage.py','scripts/hs4_attack_continuity_report.py')


def prepare():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='source_archived' or phase.get('measurement_binding'):
            raise ValueError('Expected the initial immutable source closure')
        cfg=read_json(verify(phase['protocol']))
        proof=ref(STUDY/'MEASUREMENT_LINEAGE_FIXTURE.json'); test=read_json(verify(proof))
        runtime=[ref(ROOT/f) for f in RUNTIME]
        history=ref(STUDY/'HISTORICAL_REAL_PATH_AUDIT.json'); precedent=read_json(verify(history))
        boundary=ref(STUDY/'HISTORICAL_FACT_BOUNDARY_CHECK.json'); check=read_json(verify(boundary))
        prescore=ref(STUDY/'PRE_SCORE_RUNTIME_LINEAGE_AMENDMENT.json'); fixed=read_json(verify(prescore))
        if (test['runtime']!=runtime[:3] or test['A_parity_calls']<=0
                or not len(test['trace']['mechanics']['old'])==len(test['trace']['mechanics']['rule'])==2
                or precedent['protocol']!=phase['protocol'] or precedent['source_count']!=126
                or check['historical_path_audit']!=history or any(check['counts'][f'{key}_agreement']!=126
                    for key in ('opponent_prize','own_next_prize','own_next_attack'))
                or fixed['protocol']!=phase['protocol'] or fixed['runtime']!=runtime or fixed['engineering_fixture']!=proof):
            raise ValueError('Engineering fixture does not cover the exact measurement runtime')
        model=read_json(verify(cfg['source_roster']))
        target=STUDY/'MEASUREMENT_BINDINGS.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'fixture':proof,'historical_factual_check':history,
            'historical_boundary_verified':boundary,'pre_score_runtime':prescore,
            'runtime':[ *runtime,model['windows_native']],
            'analysis_scope':'Choose one stable root by a hash of source and step before native branches. Balance all BO3 and partition by complete-source fold. Omitted simulations remain missing outcomes with conservative bounds. Label and terminal banks use distinct keyed random seeds.',
            'source_population':'Initial full cohort and any preregistered coverage-only more sources before paired scoring.',
            'calibration':'Compare A’s actual observed opponent next-turn prize and A next-turn attack events against baseline simulated event probabilities. At least 50 measurable source BO3 and no more than 15-point absolute mixed predictor bias on the opponent-prize label are required to use the simulator for candidate admission.'})
        earlier=[STUDY/x for x in ('OLD_ROUTE_ENGINEERING_FIXTURE.json','MEASUREMENT_ENGINEERING_FIXTURE.json')]
        state['budget_used']['cpu_job_wall_hours']+=(test['elapsed_cpu_seconds']+
            sum(read_json(i)['elapsed_cpu_seconds'] for i in earlier)+precedent['elapsed_cpu_seconds']+check['elapsed_cpu_seconds'])/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(
            f.stat().st_size for f in [*earlier,verify(proof),verify(history),verify(boundary),verify(prescore)])/2**30
        phase.update(status='census_admitted',measurement_binding=ref(target),historical_check=history)
        publish(state,'CENSUS_ADMITTED','Enumerate all prior-frozen complete sources without opening a terminal score',began,[target])
        print(json.dumps({'measurement':phase['measurement_binding'],'scope':phase['protocol']}),flush=True)


def expand():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='expansion_due':
            raise ValueError('Expansion needs a coverage-only shortfall')
        c=read_json(verify(p['census_metrics'])); cfg=read_json(verify(p['protocol']))
        if c['coverage_sufficient'] or c['terminal_scores_opened'] or c['duplicates']:
            raise ValueError('Invalid trigger for expansion')
        current=c['sources']; amount=cfg['cohorts']['expansion_block']
        if current+amount>cfg['cohorts']['max_development_BO3']:
            raise ValueError('Proposed expansion crosses the preregistered ceiling')
        count=len(p.get('extra_sources',[]))+1
        original=read_json(verify(cfg['development_schedule']))
        initial_runs=read_json(verify(p['source_attempt']))
        source_metrics=read_json(verify(p['source_metrics'])); raw=verify(source_metrics['source_archive']).stat().st_size
        initial_cost=p.get('source_cost_seconds',initial_runs[0]['counted_execution_seconds'])
        seconds=ceil(1.3*initial_cost*amount/source_metrics['source_BO3'])+1200
        previous_census=read_json(verify(p['census_attempt']))[0]['counted_execution_seconds']
        census_seconds=max(2100,ceil(1.3*previous_census*(current+amount)/current)+105)
        bytes_expected=ceil(2.8*raw*amount/source_metrics['source_BO3'])+256*2**20
        reserve=cfg['runtime']['physical_reserve_bytes']
        if shutil.disk_usage(ROOT).free<reserve+bytes_expected:
            p.update(status='development_limited',limitation='Measured physical capacity could not fund the coverage expansion')
            publish(s,'DEVELOPMENT_LIMITED','Archive the unresolved coverage limit',began,[])
            return
        schedule=STUDY/f'DEVELOPMENT_EXPANSION_{count}_SCHEDULE.json'
        order=STUDY/f'DEVELOPMENT_EXPANSION_{count}_ORDER.json'
        atomic_json(schedule,{**original,'source_BO3':amount,'policy_seed':20261124990+count,'at':utcnow(),
             'opponents':[{**row,'BO3':amount//8} for row in original['opponents']]})
        atomic_json(order,{'at':utcnow(),'parent_protocol':p['protocol'],'source_count':amount,'new_total':current+amount,
            'coverage_only_basis':p['census_metrics'],'cohort':f'expansion{count}','schedule':ref(schedule),
            'runtime':[ref(ROOT/f) for f in (EXTRA,'scripts/hs4_attack_follow_validate_worker.py','ptcg_lab/evaluate.py')],
            'seconds':seconds,'next_census_ceiling_seconds':census_seconds,
            'forecast_workspace_bytes':bytes_expected,'physical_reserve_bytes':reserve})
        path=AUTONOMY/'policy.json'; policy=read_json(path); budget=policy['budget']; used=s['budget_used']
        old={k:budget[k] for k in ('cpu_job_wall_hours_max','executed_research_experiments_max','new_workspace_artifacts_gib_max')}
        budget['cpu_job_wall_hours_max']=max(old['cpu_job_wall_hours_max'],
            round(used['cpu_job_wall_hours']+budget['cpu_job_wall_hours_reserved_final']+
                  (seconds+census_seconds+cfg['runtime']['pair_ceiling_seconds'])/3600+.11,2))
        budget['executed_research_experiments_max']=max(old['executed_research_experiments_max'],
            used['executed_research_experiments']+policy['stopping']['new_raw_research_runs_reserved_final']+2)
        budget['new_workspace_artifacts_gib_max']=max(old['new_workspace_artifacts_gib_max'],
            ceil(used['new_workspace_artifacts_gib']+bytes_expected/2**30+1))
        receipt=STUDY/f'DEVELOPMENT_EXPANSION_{count}_BUDGET.json'
        atomic_json(receipt,{'at':utcnow(),'order':ref(order),'old':old,'new':{k:budget[k] for k in old},
             'all_final_reserves_preserved':True,'reason':'Pre-result coverage branch, sized by actual original source costs plus 30 percent and archive margin.'})
        atomic_json(path,policy)
        p.update(status='expand_admitted',source_order=ref(order))
        p.setdefault('expansion_authorizations',[]).append(ref(receipt))
        publish(s,'EXPANSION_ADMITTED','Run the fixed development coverage block only',began,[schedule,order,receipt])


def dispatch(mode):
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!=mode+'_admitted':
            raise ValueError('No admitted measurement matches this stage')
        study=read_json(verify(phase['protocol'])); cfg=read_json(verify(phase['measurement_binding']))
        if cfg['protocol']!=phase['protocol']:
            raise ValueError('Measurement binding differs from the stage protocol')
        for item in cfg['runtime']:
            verify(item)
        sources=[{'cohort':'initial','metrics':phase['source_metrics']},*phase.get('extra_sources',[])]
        policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=state['budget_used']
        order=read_json(verify(phase['source_order'])) if mode=='expand' else None
        limit=order['seconds'] if order else phase.get('census_limit_seconds',2100) if mode=='census' else study['runtime']['pair_ceiling_seconds']
        forecast=order['forecast_workspace_bytes'] if order else 2**30
        raw=int(mode!='census'); executable=EXTRA if order else WORKER
        if order:
            assert order['parent_protocol']==phase['protocol']
            for item in order['runtime']:
                verify(item)
        if (used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+raw>cap['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
                or shutil.disk_usage(ROOT).free<study['runtime']['physical_reserve_bytes']+forecast
                or used['new_workspace_artifacts_gib']+forecast/2**30>cap['new_workspace_artifacts_gib_max']):
            raise ValueError('Registered measurement exceeds protected project budget')
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs4-attackcontinuity-{mode}_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); deadline=time.time()+limit
        input_path=run/'PARAMETERS.json'
        params={'mode':mode,'protocol':phase['protocol'],'runtime':cfg['runtime'],'sources':sources,'deadline_unix':deadline}
        if mode=='pairs':
            params['census_receipt']=phase['census_metrics']
        if order:
            params['source_order']=phase['source_order']
        atomic_json(input_path,params)
        ident={'run_id':rid,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),
               'job_kind':'HS4_attackcontinuity_'+mode,'compute_kind':'cpu','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(ident,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':ident,'params':ref(input_path),'ordinary_research_raw':bool(raw)})
        phase.update(status=mode+'_active'); phase['runs'].setdefault(mode,[]).append(rid)
        used['executed_research_experiments']+=raw; state['research_stage']['regular_raw_runs']+=raw
        state.update(active_job=ident,active_run_id=rid,current_phase='HS4_ATTACKCONTINUITY_'+mode.upper()+'_ACTIVE',
                     next_action='Observe the sole authenticated local continuity task')
        save(state); print(json.dumps(ident),flush=True)
        guard=KillOnCloseJob(); error=None; pid=None
        try:
            with (run/'worker-stdout.log').open('wb') as out,(run/'worker-stderr.log').open('wb') as err:
                with subprocess.Popen([sys.executable,str(ROOT/executable),str(input_path)],cwd=ROOT,stdout=out,stderr=err) as child:
                    pid=child.pid
                    try:
                        guard.assign(pid)
                    except BaseException:
                        child.terminate(); raise
                    try:
                        if child.wait(timeout=max(1,deadline-time.time())):
                            error=f'{mode} exited {child.returncode}'
                    except subprocess.TimeoutExpired:
                        guard.close(); child.wait(timeout=30); error=f'{mode} hit the original finite ticket'
        except Exception as exc:
            error=str(exc)
        finally:
            guard.close()
        attempts=run/'attempts.json'; atomic_json(attempts,[{'attempt':1,'result':'failed' if error else 'complete',
            'counted_execution_seconds':time.monotonic()-started,'worker_pid':pid,'GPU_seconds':0,'error':error}])
        if read_json(JOB_LOCK)!=ident:
            raise ValueError('Local job ownership changed during measurement')
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in run.rglob('*') if f.is_file())/2**30
        phase[mode+'_attempt']=ref(attempts)
        if error:
            phase.update(status=mode+'_failed',failure=error)
        else:
            index=read_json(run/'METRICS_INDEX.json'); value=read_json(verify(index['data']))
            if not index['completed'] or index['protocol']!=phase['protocol'] or index['mode']!=mode:
                raise ValueError('Measurement metrics index differs')
            phase[mode+'_metrics']=index['data']
            if order:
                if value['source_BO3']!=order['source_count'] or value['paired_scores_read']:
                    raise ValueError('Expansion source closure differs')
                phase.setdefault('extra_sources',[]).append({'cohort':order['cohort'],'metrics':index['data'],'order':phase['source_order']})
                phase['census_limit_seconds']=order['next_census_ceiling_seconds']
                phase['status']='census_admitted'
            elif mode=='pairs':
                phase['status']='pairs_archived'
            elif value['duplicates'] or value['terminal_scores_opened']:
                phase['status']='integrity_hold'
            elif value['coverage_sufficient'] or value['sources']>=study['cohorts']['max_development_BO3']:
                phase['status']='pairs_admitted'
            else:
                phase['status']='expansion_due'
        state.update(active_run_id=None,active_job=None,last_run_id=rid)
        publish(state,phase['status'].upper(),'Evaluate the frozen next gate using authentic immutable data',started,[])
        JOB_LOCK.unlink()
        if error:
            raise RuntimeError(error)
        print(json.dumps({'stage':phase['status'],'evidence':phase[mode+'_metrics'],'run':rid}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('mode',choices=('prepare','census','pairs','register-expansion','expand'))
    args=parser.parse_args()
    if args.mode=='prepare':
        prepare()
    elif args.mode=='register-expansion':
        expand()
    else:
        dispatch(args.mode)
