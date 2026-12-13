"""Preregister, run and archive the single-controller DH5 public action study."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import shutil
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
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, journals, state_for_study

STUDY = AUTONOMY/'activations/DH5-public-action-20261203'
CREATED = 1796271215
PHASE = 'DH5'


def publish(state,phase,status,message):
    phase['status'] = status
    state.update(current_phase=f'{PHASE}_{status.upper()}',next_action=message)
    save(state)
    latest = read_json(AUTONOMY/'latest-continuation.json')
    latest[PHASE] = phase
    atomic_json(AUTONOMY/'latest-continuation.json',latest)


def freeze():
    started = time.monotonic()
    with exclusive(LOCK):
        state = state_for_study()
        phases = state['forward_phases']
        old = phases['DH4']
        if PHASE in phases or old['goal']['status'] != 'complete':
            raise ValueError('The previous stage must be sealed and only one registration is allowed')
        previous = read_json(verify(old['blind_binding']))
        calibration = read_json(verify(old['calibration']))
        if not all(calibration['frozen_DH3_gates'].values()):
            raise ValueError('The panel did not pass the calibration admission')
        old_action = read_json(verify(old['action_binding']))
        schedules = [read_json(verify(cfg['schedule'])) for cfg in (previous,old_action)]
        blocked = {digest for s in schedules for digest in s['excluded_trace_sha256']}
        prior_rows = 0
        for mode,n in (('blind',208),('action_dev',64)):
            _,rows = journals(old,mode)
            if len(rows)!=n:
                raise ValueError('Prior complete series are not available for the exclusion registry')
            blocked.update(r['source_trace_sha256'] for r in rows)
            prior_rows += len(rows)
        judge = verify(old_action['unchanged_calibration_protocol'])
        panel = read_json(verify(read_json(judge)['official_formal_binding']))['opponents']
        count, chunk, limit, workers = 384,24,7200,6
        if len(panel)!=8:
            raise ValueError('The frozen eight-opponent panel changed')
        cases = [(o,s,r) for o in panel for s in (0,1) for r in range(count//16)]
        random.Random(202612030601).shuffle(cases)
        tasks = [{'id':i,'opponent':o,'seat':s,'replicate':r,'matched_slot':840000+i,'mode':'off',
                  'policy_seed':202612035100+2*i} for i,(o,s,r) in enumerate(cases)]
        audit = STUDY/'DH4_ROOT_AUDIT.json'
        report = read_json(audit)
        if report['source_BO3']!=64 or report['DH4_action_review']!=old['action_review']:
            raise ValueError('The archived diagnosis does not match the closed parent study')
        runtime = [*previous['unchanged_DH3_runtime'],*previous['runtime'],*old_action['runtime']]
        runtime += [ref(ROOT/'scripts'/name) for name in ('public_action_audit.py','public_action_worker.py',
                    'public_action_review.py','public_action_control.py')]
        runtime = list({r['path']:r for r in runtime}.values())
        for binding in runtime:
            verify(binding)
        baseline = dict(state['budget_used'])
        # Existing capacity covers roughly four GiB of new receipts, source replays and peaks.
        cap = read_json(AUTONOMY/'policy.json')['budget']
        if baseline['new_workspace_artifacts_gib']+4 > cap['new_workspace_artifacts_gib_max']:
            raise OSError('The declared local storage envelope is unavailable')
        budget = authorize(state,count//chunk+2,(count//chunk+2)*limit)
        schedule = STUDY/'PUBLIC_ACTION_SCHEDULE.json'
        atomic_json(schedule,{'at':utcnow(),'tasks':tasks,'excluded_trace_sha256':sorted(blocked)})
        protocol = STUDY/'PREREGISTRATION.json'
        atomic_json(protocol,{'at':utcnow(),'goal_created':CREATED,'controller':OWNER,
            'parent_closure':old['closure'],'root_audit':ref(audit),'admitted_calibration':old['calibration'],
            'frozen_calibration_protocol':ref(judge),'same_panel_windows_engine_downstream_policies':True,
            'DH4_action_protocol':old['action_binding'],'A':old_action['A'],'schedule':ref(schedule),'runtime':runtime,
            'source_design':{'old_BO3_excluded':prior_rows,'fresh_BO3':count,'replicates_per_opponent_seat':count//16,
                'representative_roots_per_series':1,'selection':'same uniform eligible active prompt as DH4',
                'sample_size_reason':'At the archived 2/64 rate, 384 sources yield 12 expected local passages. At 6% coverage, expected support is about 23 sources spread over 16 cells. Fixed sample, no outcome-adaptive increase.',
                'independent_unit':'Complete official-source BO3, stratify on opponent and physical seat. The native labels are paired single-game terminal utilities.'},
            'chunk_sources':chunk,'chunk_wall_seconds':limit,'max_workers_inside_one_job':workers,'budget':budget,
            'total_sources':count,'gap':old_action['minimum_practical_difference'],
            'opportunity_admission':old_action['opportunity_admission'],'extra_alternatives':2,
            'compatible_hand_draws':16,'primary_arm':'wide_16',
            'design':{'public_input':'All candidates and nominees use only the acting player view and public prior; current factual opponent hand and one independent distinct compatible hand condition evaluator-only score banks.',
                'coverage':'Cross original candidates vs up to two extra distinct legal alternatives from one-edit/rule enumeration, with family diversity preferred. Keep original action index 0 in both.',
                'precision':'Cross first eight versus all sixteen shared public selection worlds. For fixed nominees, compare first eight, last eight and full sixteen in each independent score bank. None of the score streams can nominate candidates.',
                'primary':'wide_16 vs DH1-off terminal utility in the factual bank across all eligible prompts (source inverse-inclusion weights); per changed source also report unweighted gain. Require original DH4 technical gates and chooser effects. Contrasts and gates are diagnostic, no adaptive choices or sample extension.',
                'robust_local':'Candidate must clear the DH4 practical 2.5 pp conservative terminal gap in each of the two full independent score banks. Report both banks separately from sampling uncertainty measured via fixed-nominee half-bank disagreements.',
                'training_admission':'Only one fixed public action-family transition may advance, requiring the unchanged DH4 source/opponent/seat floor within that transition and unchanged full/changed gain gates for both the primary chooser and family. Among passing families take largest development aggregate, break ties lexicographically. All fresh evaluation sources exclude every development series.',
                'no_training_if_insufficient':'Close on failed coverage or gain. A remaining candidate gap or classically inconclusive interval is retained as uncertainty, not proof no opportunities exist.',
                'next_gates':old_action['training_followup']}})
        phase = {'goal':{'status':'active','created_unix':CREATED,'thread_id':OWNER},
                 'protocol':ref(protocol),'runs':[],'cursor':0,'baseline_budget_used':baseline}
        phases[PHASE] = phase
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in (audit,schedule,protocol))/GIB
        publish(state,phase,'ready','Run disjoint registered public action sources with the unchanged calibrated judge')
        print(phase['protocol'],flush=True)


def collect(phase):
    rows = []
    for job in phase['runs']:
        if 'result' not in job:
            continue
        result = read_json(verify(job['result']))
        path = verify(result['journal'])
        rows.extend(json.loads(line) for line in path.read_text(encoding='utf-8').splitlines())
    if len({r['source_trace_sha256'] for r in rows}) != len(rows):
        raise ValueError('Accepted chunks repeat a complete source')
    return rows


def run_chunk():
    started = time.monotonic()
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'][PHASE]
        if phase['status'] not in ('ready','partial'):
            raise ValueError('Public action chunk outside its registered cursor')
        plan = read_json(verify(phase['protocol']))
        for runtime in plan['runtime']:
            verify(runtime)
        schedule = read_json(verify(plan['schedule']))
        cap = read_json(AUTONOMY/'policy.json')['budget']
        limit = plan['chunk_wall_seconds']
        used = state['budget_used']
        if (shutil.disk_usage(ROOT).free < (cap['disk_free_gib_min']+2)*GIB
                or used['new_workspace_artifacts_gib']+.5 > cap['new_workspace_artifacts_gib_max']
                or used['cpu_job_wall_hours']+limit/3600 > cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1 > cap['executed_research_experiments_max']-6):
            raise OSError('Protected capacity or CPU/raw reserve would be exceeded')
        available = psutil.virtual_memory().available/GIB
        if available<9:
            raise OSError('Insufficient available memory for the smallest registered local job')
        workers = plan['max_workers_inside_one_job'] if available>=14 else 4
        begin = phase['cursor']
        end = min(begin+plan['chunk_sources'],plan['total_sources'])
        tasks = schedule['tasks'][begin:end]
        name = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh5-public_'+uuid4().hex[:6]
        out = ROOT/'runs'/name
        out.mkdir()
        blocked = set(schedule['excluded_trace_sha256'])|{r['source_trace_sha256'] for r in collect(phase)}
        identity = {'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
                    'job_kind':'DH5_public_action','limit_seconds':limit,'workers':workers}
        deadline = time.time()+limit
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        run = {'run_id':name,'start':begin,'end':end,'identity':identity}
        phase['runs'].append(run)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'protocol':phase['protocol'],
                    'start':begin,'end':end,'deadline_unix':deadline})
        used['executed_research_experiments']+=1
        state['research_stage']['regular_raw_runs']+=1
        state.update(active_job=identity,active_run_id=name)
        publish(state,phase,'active','Harvest only this registered public action chunk')
        print(json.dumps(identity),flush=True)
        guard = KillOnCloseJob()
        children = []
        failure = None
        peak_rss = 0
        try:
            env = {**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
                   'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
            for i in range(workers):
                lane = out/f'lane-{i:02d}'
                lane.mkdir()
                source_slice = lane/'SOURCE_SLICE.json'
                atomic_json(source_slice,{'parent':plan['schedule'],'tasks':tasks[i::workers],
                                         'excluded_trace_sha256':sorted(blocked)})
                params = lane/'PARAMETERS.json'
                atomic_json(params,{'protocol':phase['protocol'],'source_slice':ref(source_slice),
                                    'deadline_unix':deadline})
                with (lane/'stdout.log').open('xb') as stdout,(lane/'stderr.log').open('xb') as stderr:
                    child = subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/public_action_worker.py'),str(params)],
                                             cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                    children.append((child,lane))
                    try: guard.assign(child.pid)
                    except BaseException: child.terminate(); child.wait(timeout=20); raise
                atomic_json(lane/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
            while any(child.poll() is None for child,_ in children):
                if time.time()>=deadline:
                    raise TimeoutError('Owned public action job hit its fixed wall time')
                for child,lane in children:
                    if child.poll() not in (0,None):
                        raise RuntimeError(f'{lane.name} exited {child.returncode}')
                rss = 0
                for child,_ in children:
                    try:
                        process = psutil.Process(child.pid)
                        for desc in [process,*process.children(recursive=True)]:
                            try: rss += desc.memory_info().rss
                            except (psutil.NoSuchProcess,psutil.AccessDenied): pass
                    except (psutil.NoSuchProcess,psutil.AccessDenied): pass
                peak_rss = max(peak_rss,rss)
                time.sleep(2)
            rows = []
            sources = set(blocked)
            receipts = []
            for i,(child,lane) in enumerate(children):
                if child.returncode:
                    raise RuntimeError(f'{lane.name} exited {child.returncode}')
                path = lane/'WORKER_RESULT.json'
                data = read_json(path)
                if data['source_slice']!=ref(lane/'SOURCE_SLICE.json'):
                    raise ValueError('Worker consumed a different frozen slot manifest')
                batch = [json.loads(s) for s in verify(data['journal']).read_text(encoding='utf-8').splitlines()]
                if [r['task'] for r in batch]!=tasks[i::workers]:
                    raise ValueError('Worker returned a different source roster')
                for row in batch:
                    verify(row['source'])
                    digest = row['source_trace_sha256']
                    if digest in sources:
                        raise ValueError('Duplicate full BO3 source across job lanes')
                    sources.add(digest)
                rows.extend(batch)
                receipts.append(ref(path))
            rows.sort(key=lambda r:r['task']['id'])
            journal = out/'PUBLIC_ACTION.jsonl'
            with journal.open('x',encoding='utf-8') as stream:
                for row in rows:
                    stream.write(json.dumps(row,separators=(',',':'))+'\n')
            receipt = out/'CHUNK_RESULT.json'
            atomic_json(receipt,{'at':utcnow(),'sources':len(rows),'lane_receipts':receipts,'journal':ref(journal),
                                'wall_seconds':time.monotonic()-started,'peak_owned_aggregate_rss_gib':peak_rss/GIB})
            phase['cursor'] = end
            run['result'] = ref(receipt)
        except Exception as exc:
            failure = str(exc)
        finally:
            guard.close()
            for child,_ in children:
                if child.poll() is None:
                    child.wait(timeout=20)
            elapsed = time.monotonic()-started
            attempt = out/'attempts.json'
            atomic_json(attempt,[{'attempt':1,'status':'failed' if failure else 'complete',
                                 'counted_execution_seconds':elapsed,'failure':failure}])
            run['attempt'] = ref(attempt)
            used['cpu_job_wall_hours']+=elapsed/3600
            used['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in out.rglob('*') if p.is_file())/GIB
            if read_json(JOB_LOCK)!=identity:
                raise ValueError('Owned public-action job lock identity changed')
            state.update(active_job=None,active_run_id=None,last_run_id=name)
            status = 'failed' if failure else 'partial' if end<plan['total_sources'] else 'sampled'
            publish(state,phase,status,'Continue only the frozen schedule and preserve all original job receipts')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(run),flush=True)
        return status


def close_development():
    from scripts.public_action_review import review
    started = time.monotonic()
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'][PHASE]
        if phase['status']!='sampled':
            raise ValueError('The entire registered count must complete before review')
        plan = read_json(verify(phase['protocol']))
        for source in plan['runtime']:
            verify(source)
        schedule = read_json(verify(plan['schedule']))
        rows = collect(phase)
        if [r['task'] for r in rows]!=schedule['tasks']:
            raise ValueError('Final analysis does not match the full frozen schedule')
        if set(schedule['excluded_trace_sha256'])&{r['source_trace_sha256'] for r in rows}:
            raise ValueError('Final analysis repeats earlier complete BO3')
        for row in rows:
            verify(row['source'])
        result = review(rows,plan)
        archive = STUDY/'PUBLIC_ACTION_RESULT.json'
        atomic_json(archive,{'at':utcnow(),'protocol':phase['protocol'],'source_chunks':[j['result'] for j in phase['runs'] if 'result' in j],
                            'source_files_hash_verified':len(rows),**result})
        phase['review'] = ref(archive)
        used = state['budget_used']
        used['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        used['new_workspace_artifacts_gib']+=archive.stat().st_size/GIB
        winner = result['selected_correction_family']
        status = 'training_admitted' if winner else 'closed_no_action_component'
        if not winner:
            decision = STUDY/'FINAL_DECISION.json'
            atomic_json(decision,{'at':utcnow(),'classification':'inconclusive_no_action_component_qualified',
                'goal':phase['goal'],'protocol':phase['protocol'],'audit':plan['root_audit'],'result':phase['review'],
                'technical_gates':result['technical_gates'],'gain_gates':result['primary_gain_gates'],
                'training_steps':0,'action_candidate_blind_BO3':0,'formal_BO3':0,'active_owned_job':None,
                'accounting_before_final_receipts':{k:used[k]-phase['baseline_budget_used'][k] for k in
                ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}})
            phase['closure'] = ref(decision)
            used['new_workspace_artifacts_gib']+=decision.stat().st_size/GIB
        publish(state,phase,status,'Freeze only the admitted public correction' if winner else
                'Archive the completed public action replication before training or formal evaluation')
        print(phase['review'],status,winner,flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','chunk','run','review'))
    args = parser.parse_args()
    if args.mode == 'freeze':
        freeze()
    elif args.mode == 'chunk':
        run_chunk()
    elif args.mode == 'run':
        while run_chunk()=='partial':
            pass
        close_development()
    else:
        close_development()
