"""Register and run the single-change DH4 looking-inventory repair."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle

STUDY=AUTONOMY/'activations/DH4-own-looking-prior-20261202'
CREATED=1796210457
GIB=2**30


def state_for_study():
    state=read_json(AUTONOMY/'state.json');idle(state);return state


def publish(state,phase,status,message):
    phase['status']=status; state.update(current_phase='DH4_'+status.upper(),next_action=message)
    save(state); latest=read_json(AUTONOMY/'latest-continuation.json');latest['DH4']=phase;atomic_json(AUTONOMY/'latest-continuation.json',latest)


def journals(phase,mode):
    items=[];rows=[]
    for job in phase['runs']:
        if job['mode']!=mode or not job.get('result'):continue
        receipt=read_json(verify(job['result'])); results=[json.loads(line) for line in verify(receipt['journal']).read_text(encoding='utf-8').splitlines()]
        if len(results)!=receipt['accepted_complete_sources']:raise ValueError('Bound source counts differ')
        items.append(job['result']); rows.extend(results)
    if len({row['source_trace_sha256'] for row in rows})!=len(rows):raise ValueError('Repeated full BO3 sources')
    return items,rows


def register():
    started=time.monotonic()
    with exclusive(LOCK):
        state=state_for_study();stages=state['forward_phases'];old=stages['DH3'];dh1=stages['DH1']
        if 'DH4' in stages or old['status']!='closed_calibration_gate':raise ValueError('One new study follows the sealed DH3')
        validate,rows=journals(old,'blind'); proof=read_json(verify(old['visible_looking_balance_proof'])); prior=read_json(verify(old['protocol'])); old_plan=read_json(verify(old['blind_protocol']))
        for component in old_plan['runtime']:verify(component)
        verify(old['closure']);verify(old['blind_review']);verify(dh1['endpoint'])
        if len(rows)!=128 or len(proof['checks'])!=9:raise ValueError('Wrong archived setup')
        by_id={row['task']['id']:row for row in rows};cases=[];covered=set()
        for check in proof['checks']:
            row=by_id[check['slot']]; root,=row['roots']
            if row['source']!=check['source'] or root['step']!=check['step'] or root.get('unavailable_reason')!='frozen_joint_prior_no_support':raise ValueError('Original unavailable root mismatch')
            verify(row['source']); cases.append({'step':root['step'],'rescue':True,'bound_source':{k:row[k] for k in ('source','task')}})
        for row in rows:
            root,=row['roots']; name=row['task']['opponent']
            if name not in covered and root['status']=='scored' and len(root['worlds'])==8:
                covered.add(name);cases.append({'step':root['step'],'rescue':False,'bound_source':{k:row[k] for k in ('source','task')}})
        if len(cases)!=17:raise ValueError('The bound controls must cover all eight opponents')
        baseline=dict(state['budget_used']);budget=authorize(state,10,12*3600)
        STUDY.mkdir(); roster=STUDY/'FIXTURE_ROSTER.json'
        atomic_json(roster,{'at':utcnow(),'cases':cases,'calibration_input_journals':validate,'fixture_only':True})
        protocol=STUDY/'PREREGISTRATION.json';fix=ref(ROOT/'ptcg_lab/own_looking_prior.py')
        atomic_json(protocol,{'at':utcnow(),'goal_created':CREATED,'controller':OWNER,'DH3_closure':old['closure'],'DH3_calibration':old['protocol'],
            'DH3_blind':old['blind_protocol'],'DH3_result':old['blind_review'],'frozen_DH1_off':dh1['endpoint'],
            'DH3_visible_looking_proof':old['visible_looking_balance_proof'],'fixture':ref(roster),'only_change':fix,
            'change':'When old own-card conservation fails, include the distinct acting-seat card IDs and serials visible in the current looking zone if that closes the same inventory. Keep already supported states byte-identical. All policy observations, legal actions, reconstruction, RNG, priors, opponents, horizons, censoring calculations and acceptance gates are frozen.',
            'fixture_gate':'9/9 former cold roots inventory conservation against isolated native reference, 72/72 material-checked worlds and exact ordered menu/native step; 8 unaffected roots and their 64 original worlds exact. Fixture gives no probability, training or new BO3 credit.',
            'blind_design':'New complete BO3. Use the DH3 conservative gate, bootstrap, controls, representative root and per-root 8 worlds unchanged. Based on the closed DH3 sample SD and coverage, plan to 5 pp nominal 95% half-width, DH3 minimum 128, round upward to a multiple of the 16 opponent/seat cells before any opening. No outcome-based extension.',
            'acceptance':prior['acceptance'],'downstream_gate':prior['downstream_gate'],'budget':budget})
        phase={'goal':{'status':'active','created_unix':CREATED,'thread_id':OWNER},'protocol':ref(protocol),'fixture_roster':ref(roster),
               'runs':[],'baseline_budget_used':baseline,'blind_cursor':0}
        stages['DH4']=phase; state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in (roster,protocol))/GIB
        publish(state,phase,'fixture_ready','Restore the nine known inventory failures and eight unaffected controls in the native engine')
        print(json.dumps({'protocol':ref(protocol),'fixture':ref(roster)}),flush=True)


def freeze_blind():
    started=time.monotonic()
    with exclusive(LOCK):
        state=state_for_study();stages=state['forward_phases'];phase=stages['DH4'];old=stages['DH3'];dh1=stages['DH1']
        if phase['status']!='fixture_complete':raise ValueError('Technical native parity is required before freezing a new scientific sample')
        protocol=read_json(verify(phase['protocol'])); fixture=read_json(verify(phase['fixture']))
        if (fixture['recovered_roots'],fixture['native_repaired_worlds'],fixture['native_unchanged_worlds'])!=(9,72,64):raise ValueError('The fixed acceptance must pass')
        old_binding=read_json(verify(old['blind_protocol'])); result=read_json(verify(old['blind_review'])); arm=result['results']['arms']['panel']
        sd=arm['same_source_standard_deviation']; coverage=arm['full_bank_source_count']/result['results']['source_BO3']
        target=16*math.ceil(max(128,(1.96*sd/.05)**2/coverage)/16)
        blocked=set(read_json(verify(old_binding['schedule']))['excluded_trace_sha256'])
        for mode in ('development','blind'):
            _,rows=journals(old,mode);blocked.update(r['source_trace_sha256'] for r in rows)
        dh1_result=read_json(verify(dh1['final_result']))
        for label in dh1_result['original_source_ledgers']:
            blocked.update(r['actor_trace_sha256'] for r in read_json(verify(label))['sources'])
        contract=read_json(verify(protocol['DH3_calibration']));panel=read_json(verify(contract['official_formal_binding']))['opponents']
        cases=[(opponent,seat,rep) for opponent in panel for seat in (0,1) for rep in range(target//16)]
        random.Random(202612024508).shuffle(cases)
        tasks=[{'id':i,'opponent':opponent,'seat':seat,'replicate':rep,'matched_slot':810000+i,'mode':'off','policy_seed':202612025100+2*i}
               for i,(opponent,seat,rep) in enumerate(cases)]
        chunk=32;limit=5400;budget=authorize(state,math.ceil(target/chunk)+2,math.ceil(target/chunk)*limit)
        roster=STUDY/'BLIND_SCHEDULE.json';atomic_json(roster,{'at':utcnow(),'tasks':tasks,'excluded_trace_sha256':sorted(blocked)})
        path=STUDY/'BLIND_BINDING.json'
        atomic_json(path,{'at':utcnow(),'protocol':phase['protocol'],'accepted_fixture':phase['fixture'],'schedule':ref(roster),
            'same_engine_and_official_opponents':protocol['DH3_calibration'],'unchanged_DH3_runtime':old_binding['runtime'],
            'runtime':[ref(ROOT/name) for name in ('ptcg_lab/own_looking_prior.py','scripts/looking_prior_worker.py','scripts/looking_prior_analysis.py')],
            'independent_BO3':target,'per_opponent_seat':target//16,'representative_roots_per_BO3':1,'worlds_per_root':8,
            'sampling_design':{'archived_residual_SD':sd,'archived_full_bank_coverage':coverage,'nominal_halfwidth':.05,'freeze_before_outcomes':True},
            'chunk_BO3':chunk,'seconds_limit_per_chunk':limit,'original_gates':protocol['acceptance'],'budget':budget})
        phase['blind_binding']=ref(path);state['budget_used']['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in (roster,path))/GIB
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        publish(state,phase,'blind_ready','Run only the new fixed 16-stratum calibration sources')
        print(json.dumps({'binding':phase['blind_binding'],'sources':target}),flush=True)


def freeze_action():
    started=time.monotonic()
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases']['DH4']
        if phase['status']!='action_development_ready':raise ValueError('Frozen independent calibration must pass all gates first')
        calibration=read_json(verify(phase['calibration'])); assert all(calibration['frozen_DH3_gates'].values())
        blind=read_json(verify(phase['blind_binding'])); schedule=read_json(verify(blind['schedule']))
        blocked=set(schedule['excluded_trace_sha256']);_,rows=journals(phase,'blind');blocked.update(r['source_trace_sha256'] for r in rows)
        card=read_json(verify(phase['protocol'])); original=read_json(verify(card['DH3_calibration'])); panel=read_json(verify(original['official_formal_binding']))['opponents']
        base=read_json(verify(original['DH1_protocol']))['A']; target=64; chunk=8;limit=5400
        strata=[(opponent,seat,rep) for opponent in panel for seat in (0,1) for rep in range(target//16)]
        random.Random(202612024509).shuffle(strata)
        tasks=[{'id':i,'opponent':op,'seat':seat,'replicate':rep,'matched_slot':820000+i,'mode':'off','policy_seed':202612025700+2*i}
               for i,(op,seat,rep) in enumerate(strata)]
        budget=authorize(state,math.ceil(target/chunk)+2,math.ceil(target/chunk)*limit)
        roster=STUDY/'ACTION_DEVELOPMENT_SCHEDULE.json'; atomic_json(roster,{'at':utcnow(),'tasks':tasks,'excluded_trace_sha256':sorted(blocked)})
        contract=STUDY/'ACTION_DEVELOPMENT_BINDING.json'
        atomic_json(contract,{'at':utcnow(),'calibration_admission':phase['calibration'],'calibration':phase['blind_binding'],
             'unchanged_calibration_protocol':card['DH3_calibration'],'A':base,'schedule':ref(roster),'independent_BO3':target,
             'per_opponent_seat':target//16,'chunk_BO3':chunk,'seconds_limit_per_chunk':limit,'budget':budget,
             'runtime':[ref(ROOT/name) for name in ('ptcg_lab/own_looking_prior.py','scripts/looking_action_worker.py','scripts/looking_action_analysis.py')],
             'candidates':['DH1-off original full action','frozen A full action','one public tactical heuristic full action'],
             'sample':'One uniform eligible representative root per independent BO3; count off-policy coverage conservatively only at assayed roots. All legal alternatives also counted over factual prompts. Two information states: actual current hand (offline-only) and first distinct compatible hand drawn from an independent prior stream.',
             'worlds_per_bank':{'n':8,'counterhand_draws':8},'minimum_practical_difference':.025,
             'native_execution':'Identical world and RNG before each candidate. Same proven frozen official opponent and DH1 continuation through the original root-turn+2 boundary, followed by the original common rule. Score game terminal in original physical seat. Preserve cutoff via [0,1]. Legacy judges re-evaluate the first independent score world for attribution only.',
             'opportunity_admission':{'minimum_robust_category_sources':12,'minimum_opponents':4,'minimum_each_seat':4,
                 'minimum_positive_chooser_increment_all_eligible':.0025,'minimum_gain_when_actually_changed':.025,
                 'strict_positive_conservative_lower95':True,'minimum_terminal_label_coverage':.85,'minimum_representative_scored_coverage':.75},
             'training_followup':card['downstream_gate'],'no_outcome_adaptive_extension':True})
        phase.update(action_binding=ref(contract),action_dev_cursor=0)
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(contract.stat().st_size+roster.stat().st_size)/GIB
        publish(state,phase,'action_dev_ready','Run the independent representative action comparison; calibration sources excluded')
        print(json.dumps({'contract':phase['action_binding'],'sources':target}),flush=True)


def run(mode):
    started=time.monotonic()
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases']['DH4']; old=state['forward_phases']['DH3'];fixture=mode=='fixture';action=mode=='action_dev'
        if phase['status'] not in (mode+'_ready',mode+'_partial',mode+'_failed'):
            raise ValueError('Native job outside the registered sole-controller phase')
        proto=read_json(verify(phase['protocol']));old_runtime=read_json(verify(old['blind_protocol']))['runtime']
        binding_key='action_binding' if action else 'blind_binding'
        limit=1800 if fixture else read_json(verify(phase[binding_key]))['seconds_limit_per_chunk']
        cap=read_json(AUTONOMY/'policy.json')['budget']
        if shutil.disk_usage(ROOT).free<(cap['disk_free_gib_min']+2)*GIB:raise OSError('Protected local physical reserve')
        authorize(state,1,limit)
        name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh4-'+mode+'_'+uuid4().hex[:6]; out=ROOT/'runs'/name;out.mkdir()
        if fixture:
            first=0;end=17;target=17;slice_ref=phase['fixture_roster'];runtime=[proto['only_change'],ref(ROOT/'scripts/looking_prior_fixture.py')];child_protocol=phase['protocol']
        else:
            sealed=read_json(verify(phase[binding_key])); new=read_json(verify(sealed['schedule']));first=phase[mode+'_cursor'];target=sealed['independent_BO3'];end=min(target,first+sealed['chunk_BO3'])
            available=set(new['excluded_trace_sha256']); _,records=journals(phase,mode);available.update(r['source_trace_sha256'] for r in records)
            if any(x['mode']==mode and not x.get('result') for x in phase['runs']):
                raise ValueError('Reconcile the original matching source-slot prefix before retry')
            subset=out/'SOURCE_SLICE.json';atomic_json(subset,{'parent':sealed['schedule'],'tasks':new['tasks'][first:end],'excluded_trace_sha256':sorted(available)})
            slice_ref=ref(subset);runtime=sealed['runtime'];child_protocol=phase['action_binding'] if action else proto['DH3_calibration']
        for component in [*old_runtime,*runtime]:verify(component)
        parameters=out/'PARAMETERS.json'; deadline=time.time()+limit
        atomic_json(parameters,{'mode':mode,'deadline_unix':deadline,'protocol':child_protocol,'DH4_protocol':phase['protocol'],
            'source_slice':slice_ref,'runtime':[*runtime,*old_runtime]})
        identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','job_kind':'DH4_'+mode,'limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:json.dump(identity,stream)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'parameters':ref(parameters)})
        row={'run_id':name,'mode':mode,'start':first,'end':end};phase['runs'].append(row)
        used=state['budget_used'];used['executed_research_experiments']+=1;state['research_stage']['regular_raw_runs']+=1
        state.update(active_job=identity,active_run_id=name); publish(state,phase,mode+'_active','Read bound source and technical coverage only')
        print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob();child=None;failure=None
        try:
            entry='looking_prior_fixture.py' if fixture else 'looking_action_worker.py' if action else 'looking_prior_worker.py'
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
            with (out/'stdout.log').open('xb') as stdout,(out/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts'/entry),str(parameters)],cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                try:guard.assign(child.pid)
                except BaseException:child.terminate();child.wait(timeout=20);raise
                atomic_json(out/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
                if child.wait(timeout=max(1,deadline-time.time())):raise RuntimeError(f'Bounded worker exited {child.returncode}')
            receipt=out/('LOOKING_FIXTURE_RESULT.json' if fixture else 'CALIBRATION_RESULT.json'); summary=read_json(receipt)
            if summary['source_slice']!=slice_ref:raise ValueError('Worker output changed its source binding')
            if fixture:
                if not summary['same_frozen_actions'] or summary['recovered_roots']!=9:raise ValueError('Some fixture root was not rescued')
                phase['fixture']=ref(receipt)
            else:
                verify(summary['journal'])
                if summary['accepted_complete_sources']!=end-first:raise ValueError('Blind chunk did not fill its committed slots')
                phase[mode+'_cursor']=end
            row['result']=ref(receipt)
        except Exception as error:failure=str(error)
        finally:
            guard.close()
            if child and child.poll() is None:child.wait(timeout=20)
            elapsed=time.monotonic()-started;attempt=out/'attempts.json'
            atomic_json(attempt,[{'attempt':1,'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,'failure':failure}]);row['attempt']=ref(attempt)
            used['cpu_job_wall_hours']+=elapsed/3600;used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/GIB
            if read_json(JOB_LOCK)!=identity:raise ValueError('Owned job lock identity changed')
            state.update(active_job=None,active_run_id=None,last_run_id=name)
            status=mode+'_failed' if failure else mode+'_partial' if not fixture and end<target else mode+'_complete'
            publish(state,phase,status,'Read the native proof or advance only the current sealed blind cursor');JOB_LOCK.unlink()
        if failure:raise RuntimeError(failure)
        print(json.dumps(row),flush=True)
        return status


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('mode',choices=('register','fixture','freeze-blind','blind','blind-all','freeze-action','action-all'));args=cli.parse_args()
    if args.mode=='register':register()
    elif args.mode=='freeze-blind':freeze_blind()
    elif args.mode=='blind-all':
        while run('blind')=='blind_partial':pass
    elif args.mode=='freeze-action':freeze_action()
    elif args.mode=='action-all':
        while run('action_dev')=='action_dev_partial':pass
    else:run(args.mode)
