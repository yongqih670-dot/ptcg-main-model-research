"""Bind and supervise the DH6 bounded label precision pilot."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.decision_opportunity_probe import rank
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.target_selection_audit import CONTEXTS, STUDY

CREATED = 1796380640


def publish(state,phase,status,message):
    from scripts.hs4_run_local import save

    phase['status'] = status
    state.update(current_phase=f'DH6_{status.upper()}',next_action=message)
    save(state)
    latest = read_json(AUTONOMY/'latest-continuation.json')
    latest['DH6'] = phase
    atomic_json(AUTONOMY/'latest-continuation.json',latest)


def bound_cases(audit):
    result = []
    for context in CONTEXTS:
        rows = [q for q in audit['root_examples'] if q['context']==context and len(q['old_pair_gains'])==2]
        rows.sort(key=lambda q:rank(q['source_trace_sha256'],'DH6_precision_representative',q['step']))
        for unit in rows[:3]:
            result.append({**unit,'stratum':'uniform_among_archived_changed_roots','slot':len(result),
                           'eligible_for_expansion':unit is rows[0],'verify_exact_old_16':False})
        used = {q['source_trace_sha256'] for q in result}
        criteria = (
            ('old_both_positive',lambda q:q['old_both_pass']),
            ('old_both_negative',lambda q:max(d[2] for d in q['old_pair_gains'].values())<=-.025),
            ('old_halves_disagree',lambda q:q['old_score_half_pass'][0]!=q['old_score_half_pass'][1]),
        )
        for label, fn in criteria:
            unit = next(q for q in rows if q['source_trace_sha256'] not in used and fn(q))
            used.add(unit['source_trace_sha256'])
            result.append({**unit,'stratum':label,'slot':len(result),
                           'eligible_for_expansion':label=='old_halves_disagree',
                           'verify_exact_old_16':label=='old_both_positive'})
    return result


def freeze():
    started = time.monotonic()
    with exclusive(LOCK):
        state = state_for_study()
        stages = state['forward_phases']
        old = stages['DH5']
        if 'DH6' in stages or old['goal']['status']!='complete':
            raise ValueError('DH6 must follow the completed DH5')
        old_plan = read_json(verify(old['protocol']))
        audit_path = STUDY/'DH5_NATIVE_CONTEXT_AUDIT.json'
        audit = read_json(audit_path)
        if audit['original_study']!=old['protocol'] or audit['original_result']!=old['review']:
            raise ValueError('Historical audit does not identify the frozen DH5')
        runtime = [*old_plan['runtime'],*(ref(ROOT/'scripts'/s) for s in (
            'target_selection_audit.py','target_selection_precision.py','target_selection_control.py'))]
        for binding in runtime:
            verify(binding)
        cases = bound_cases(audit)
        if len({c['source_trace_sha256'] for c in cases})!=12:
            raise ValueError('Precision panel must have 12 independent archived sources')
        limit = 21600
        baseline = dict(state['budget_used'])
        budget = authorize(state,3,limit+10800)
        protocol = STUDY/'PREREGISTRATION.json'
        atomic_json(protocol,{'at':utcnow(),'goal_created':CREATED,'controller':OWNER,'DH5_result':old['review'],
            'DH5_binding':old['protocol'],'DH5_full_source_chunks':audit['original_jobs'],'raw_context_audit':ref(audit_path),
            'judge_admission':old_plan['admitted_calibration'],'calibration_protocol':old_plan['frozen_calibration_protocol'],
            'frozen_A':old_plan['A'],'official_engine':audit['official_engine'],'paired_engine':audit['paired_engine'],'runtime':runtime,
            'cases':cases,'gap':.025,'expansion_min_paired_sd':.15,'expansion_min_abs_point':.025,
            'precision_pilot':{'selected_pairs':12,'contexts':CONTEXTS,'strata':'Per context, three uniformly hashed historical changed roots with both conditioned hands, and an additional old positive, old negative, and half-disagreement case. Each source is historical development only.',
                'exact_16':'One anchored chosen positive per context, both hands, original seed and original scoring path, paired aggregate parity.',
                'independent_64':'Two batches of 32 per hand. The factual and distinct compatible current hands match the historical condition; all future worlds freshly sampled. Compare fixed DH5 original and fixed public nominee without selecting on scores.',
                'expand_128':'At most four prechosen representatives/uncertain controls, with first-64 result uncertain, paired SD >= .15 and absolute point >= .025 on at least one hand. Two further independent batches of 32 per hand. Report primary first-64 statistics before adaptive extensions.',
                'local_label':'Both hands must clear the 2.5 pp censoring-conservative point gap with the approximate two-sided 95% bound excluding zero in the same direction. Intervals use Bonferroni Wilson limits of half-unit signed events, adding worst-case censoring range. Report unresolved and label agreement.',
                'complete_action':'Use native exact ordered action arrays and audit each consecutive prompt of the same selection effect. All later choices use frozen DH1. Recognize a pure reorder only with the same selected multiset and matching visible state plus next menu on the same turn. Preserve both original terminal outcomes for audit.',
                'parity':'Both arms share each world and each pre-root engine RNG reset. Replay the isolated fully observed factual route through the unchanged legal menus, paired seeds and frozen original opponent. No actual hidden state is passed to an actor.'},
            'fresh_data_followup':{'starting_frequency_sample':64,'sample_before_training':'Fresh fixed panel, every opponent and seat balanced. Measure all prompt counts and co-occurrence, sample up to one opportunity per type/source independently of recorded outcome. Keep a uniform representative sample for estimating actual coverage and weight target enrichment by inclusion.',
                'training_sources':'After measuring label decision rate and actual cost, lock a fixed nested 1:2:4 source design, all through fresh independent complete BO3. Source BO3 group, not individual prompt or world, controls training, tuning and holdout separation.',
                'diagnosis':'If the repeated score is biased by legal completion or terminal reconstruction, identify the causal difference under root parity. If insufficient precision remains, retain uncertain pairs and restrict training to certified labels; require sufficient training sources in addition to the minimum development opportunity threshold. Do not use the official holdout to recover fit.',
                'candidate_training':'Only one supported context; freeze base and other search; all same features, capacity and optimizer across public and predicted hand fit, use rank-target pair terminal deltas, reserve original action for uncertain solutions; truth only offline and authorized research.',
                'candidate_blind':'One frozen candidate, fresh sources. Per changed root >= +2.5 pp, all eligible >= +0.25 pp, 95% conservative lower bounds >0, plus verified coverage and predicted increment over matched public if claimed.',
                'formal':'Use newly frozen equal-opponent and seat complete BO3 at matched budget, 5600 per arm planning reference, exact n locked before seeing results. Require candidate minus DH1-off at least +5 pp and conservative 95% lower >0. Compare matched public and deployable prediction separately; require >0 with lower >0 for an independent predicted-hand claim. Truth research arm only. No phase exit or budget exhaustion constitutes proof of strength.'},
            'frozen_pilot_limits':{'max_owned_process_lanes':6,'max_wall_seconds':limit,'source_scope':'archived only',
                                  'max_worlds':12*2*64+4*2*64+2*2*16},'budget':budget})
        phase = {'goal':{'status':'active','created_unix':CREATED,'thread_id':OWNER},'protocol':ref(protocol),
                 'runs':[],'baseline_budget_used':baseline}
        stages['DH6'] = phase
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(audit_path.stat().st_size+protocol.stat().st_size)/GIB
        publish(state,phase,'precision_ready','Run only the preregistered native label precision pilot')
        print(phase['protocol'],flush=True)


def run():
    started = time.monotonic()
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases']['DH6']
        if phase['status']!='precision_ready':
            raise ValueError('Native pilot is outside its preregistered state')
        plan = read_json(verify(phase['protocol']))
        for item in plan['runtime']:
            verify(item)
        limit = plan['frozen_pilot_limits']['max_wall_seconds']
        cap = read_json(AUTONOMY/'policy.json')
        used = state['budget_used']
        if (shutil.disk_usage(ROOT).free/GIB<cap['budget']['disk_free_gib_min']+2
                or used['cpu_job_wall_hours']+limit/3600>cap['budget']['cpu_job_wall_hours_max']-cap['budget']['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1>cap['budget']['executed_research_experiments_max']-cap['stopping']['new_raw_research_runs_reserved_final']):
            raise OSError('Protected compute, raw-job or storage reserve would be exceeded')
        lanes = plan['frozen_pilot_limits']['max_owned_process_lanes']
        if psutil.virtual_memory().available/GIB<13:
            raise OSError('Available Windows memory is below the pinned pilot working set')
        name = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-precision_'+uuid4().hex[:6]
        out = ROOT/'runs'/name
        out.mkdir()
        identity = {'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
                    'job_kind':'DH6_precision','limit_seconds':limit,'workers':lanes}
        deadline = time.time()+limit
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'protocol':phase['protocol'],'deadline_unix':deadline})
        account = {'run_id':name}
        phase['runs'].append(account)
        used['executed_research_experiments']+=1
        state['research_stage']['regular_raw_runs']+=1
        state.update(active_job=identity,active_run_id=name)
        publish(state,phase,'precision_active','Harvest the original bounded native precision job')
        print(json.dumps(identity),flush=True)
        jobs = []
        failure = None
        guard = KillOnCloseJob()
        try:
            env = {**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
                   'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
            for i in range(lanes):
                lane = out/f'lane-{i:02d}'
                lane.mkdir()
                params = lane/'PARAMETERS.json'
                atomic_json(params,{'protocol':phase['protocol'],'deadline_unix':deadline,'cases':plan['cases'][i::lanes]})
                with (lane/'stdout.log').open('xb') as stdout,(lane/'stderr.log').open('xb') as stderr:
                    child = subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/target_selection_precision.py'),str(params)],
                                             cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                    jobs.append((child,lane))
                    try:
                        guard.assign(child.pid)
                    except BaseException:
                        child.terminate()
                        child.wait(timeout=20)
                        raise
                atomic_json(lane/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
            while any(p.poll() is None for p,_ in jobs):
                if time.time()>deadline:
                    raise TimeoutError('The pilot reached its hard deadline')
                for child,lane in jobs:
                    if child.poll() not in (None,0):
                        raise RuntimeError(f'{lane.name} exited with {child.returncode}')
                time.sleep(2)
            rows = []
            journals = []
            for i,(child,lane) in enumerate(jobs):
                if child.returncode:
                    raise RuntimeError(f'{lane.name} exited with {child.returncode}')
                receipt = read_json(lane/'RESULT.json')
                journal = verify(receipt['journal'])
                partial = [json.loads(row) for row in journal.read_text(encoding='utf-8').splitlines()]
                if [r['case'] for r in partial]!=plan['cases'][i::lanes]:
                    raise ValueError('Native output changed a frozen case binding')
                rows.extend(partial)
                journals.append(receipt['journal'])
            rows.sort(key=lambda r:r['case']['slot'])
            summary = {}
            for ctx,name_ in CONTEXTS.items():
                cases = [r for r in rows if r['case']['context']==ctx]
                scored = [r for r in cases if 'initial_64' in r]
                exact = [b['match'] for r in scored for b in r['historical_16_reproduction'].values()]
                summary[name_] = {'cases':len(cases),'scored':len(scored),'historical_16_exact':exact,
                    'initial_64':dict(Counter(r['label_64'] for r in scored)),
                    'final':dict(Counter(r['final_label'] for r in scored)),
                    'expansions':sum(r['expanded'] for r in scored),'equal_batch_labels':sum(len(set(r['initial_batch_labels']))==1 for r in scored),
                    'same_direction_non_uncertain_batches':sum(r['initial_batch_labels'] in (['positive','positive'],['negative','negative']) for r in scored),
                    'worlds':sum(x['n'] for r in scored for x in r['final'].values()),
                    'median_case_seconds':statistics.median(r['elapsed_seconds'] for r in cases)}
            report = STUDY/'LABEL_PRECISION_RESULT.json'
            atomic_json(report,{'at':utcnow(),'protocol':phase['protocol'],'journals':journals,'summary':summary,
                               'old_cases_only':True,'fresh_BO3':0,'training_steps':0,'formal_BO3':0})
            account['result'] = ref(report)
            phase['precision_review'] = account['result']
        except Exception as error:
            failure = str(error)
        finally:
            guard.close()
            for child,_ in jobs:
                if child.poll() is None:
                    child.wait(timeout=20)
            elapsed = time.monotonic()-started
            attempts = out/'attempts.json'
            atomic_json(attempts,[{'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,'failure':failure}])
            account['attempt'] = ref(attempts)
            used['cpu_job_wall_hours']+=elapsed/3600
            artifact_bytes = sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
            if 'result' in account:
                artifact_bytes+=verify(account['result']).stat().st_size
            used['new_workspace_artifacts_gib']+=artifact_bytes/GIB
            if read_json(JOB_LOCK)!=identity:
                raise ValueError('Active job ownership differs from the Native DH6 lock')
            state.update(active_job=None,active_run_id=None,last_run_id=name)
            status = 'precision_failed' if failure else 'precision_complete'
            publish(state,phase,status,'Review active DH6 precision result and freeze the new-source pilot')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(account,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    args = parser.parse_args()
    freeze() if args.mode=='freeze' else run()
