"""Freeze and run the fresh DH6 opportunity survey without accessing score labels."""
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
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.public_action_control import collect
from scripts.target_selection_audit import CONTEXTS, STUDY
from scripts.target_selection_control import publish


def freeze(state,phase):
    if phase['status']!='precision_complete':
        raise ValueError('Survey registration requires the precision receipt')
    started = time.monotonic()
    parent = read_json(verify(phase['protocol']))
    old = state['forward_phases']['DH5']
    old_protocol = read_json(verify(old['protocol']))
    old_schedule = read_json(verify(old_protocol['schedule']))
    excluded = set(old_schedule['excluded_trace_sha256'])
    excluded.update(r['source_trace_sha256'] for r in collect(old))
    calibration = read_json(verify(parent['calibration_protocol']))
    opponent_names = tuple(read_json(verify(calibration['official_formal_binding']))['opponents'])
    if len(opponent_names)!=8:
        raise ValueError('Unexpected frozen opponent panel')
    block = [(o,s,i) for o in opponent_names for s in (0,1) for i in range(4)]
    random.Random(202612040405).shuffle(block)
    tasks = [{'id':i,'opponent':o,'seat':s,'replicate':r,'matched_slot':850000+i,'mode':'off',
              'policy_seed':202612045200+2*i} for i,(o,s,r) in enumerate(block)]
    limit = 10800
    runtime = [*parent['runtime'],ref(ROOT/'scripts/target_selection_intake.py'),
               ref(ROOT/'scripts/target_selection_intake_control.py')]
    budget = authorize(state,2,limit+900)
    contract = STUDY/'INTAKE_BINDING.json'
    atomic_json(contract,{'at':utcnow(),'parent':phase['protocol'],'calibration_protocol':parent['calibration_protocol'],
        'limit_seconds':limit,'runtime':runtime,'tasks':tasks,'schedule_exclusions':sorted(excluded),'budget':budget,
        'sources':64,'per_opponent_seat':4,'label_use':'No strength or terminal counterfactual labels. Use complete BO3 only for opportunity coverage and fresh development design.',
        'sample':'Select at most one initial eligible effect per context and one uniform representative root from all eligible active prompts. RNG key uses the exogenous task seed. Keep no-root, no-token, deck selection and forced counts.',
        'effect_continuation':'Consecutive prompts sharing round, turn, native context, and effect source belong to the same effect. Sample its first nonforced prompt, including when preceded by forced prompts. Count a prompt after a context change as a separate event. Report raw prompt frequency alongside effect counts.'})
    phase['intake_binding'] = ref(contract)
    state['budget_used']['new_workspace_artifacts_gib']+=contract.stat().st_size/GIB
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
    publish(state,phase,'intake_ready','Generate only the sealed opportunity survey sources')
    print(phase['intake_binding'],flush=True)


def summarize(rows):
    out = {}
    for ctx,name in CONTEXTS.items():
        stats = [r['by_context'][str(ctx)] for r in rows]
        out[name] = {'raw_nonforced_prompts':sum(x['raw_nonforced_prompts'] for x in stats),
            'sources_with_target':sum(x['eligible_initial_effects']>0 for x in stats),
            'eligible_initial_effects':sum(x['eligible_initial_effects'] for x in stats),
            'all_effect_events_including_forced':sum(x['all_effect_events_including_forced'] for x in stats),
            'eligible_initial_with_native_token':sum(x['initial_menu_coverage'][0] for x in stats),
            'eligible_initial_non_deck_context':sum(x['initial_menu_coverage'][1] for x in stats),
            'roots_sampled':sum(x['sample'] is not None for x in stats),
            'representative_uniform_roots':sum(r.get('representative') is not None and r['representative'][1]==ctx for r in rows),
            'source_seat_counts':dict(Counter(r['task']['seat'] for r,x in zip(rows,stats,strict=True) if x['eligible_initial_effects']))}
    return out


def run(state,phase):
    if phase['status']!='intake_ready':
        raise ValueError('Fresh survey is outside its sealed run cursor')
    started = time.monotonic()
    contract = read_json(verify(phase['intake_binding']))
    for item in contract['runtime']:
        verify(item)
    limit = contract['limit_seconds']
    cap = read_json(AUTONOMY/'policy.json')
    used = state['budget_used']
    free = psutil.virtual_memory().available/GIB
    if (shutil.disk_usage(ROOT).free/GIB<cap['budget']['disk_free_gib_min']+2
            or used['cpu_job_wall_hours']+limit/3600>cap['budget']['cpu_job_wall_hours_max']-cap['budget']['cpu_job_wall_hours_reserved_final']
            or used['executed_research_experiments']+1>cap['budget']['executed_research_experiments_max']-cap['stopping']['new_raw_research_runs_reserved_final']
            or free<9):
        raise OSError('The protected project resource margin is unavailable')
    lanes = 6 if free>=13 else 4
    name = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-intake_'+uuid4().hex[:6]
    folder = ROOT/'runs'/name
    folder.mkdir()
    identity = {'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
                'job_kind':'DH6_intake','limit_seconds':limit,'workers':lanes}
    deadline = time.time()+limit
    with JOB_LOCK.open('x',encoding='utf-8') as stream:
        json.dump(identity,stream)
    atomic_json(folder/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'protocol':phase['intake_binding'],'deadline_unix':deadline})
    row = {'run_id':name}
    phase['runs'].append(row)
    used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=identity,active_run_id=name)
    publish(state,phase,'intake_active','Monitor the single owned fresh source survey')
    print(json.dumps(identity),flush=True)
    jobs = []
    failure = None
    guard = KillOnCloseJob()
    try:
        env = {**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
               'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        tasks = contract['tasks']
        for i in range(lanes):
            lane = folder/f'lane-{i:02d}'
            lane.mkdir()
            params = lane/'PARAMETERS.json'
            atomic_json(params,{'protocol':phase['intake_binding'],'deadline_unix':deadline,'tasks':tasks[i::lanes]})
            with (lane/'stdout.log').open('xb') as stdout,(lane/'stderr.log').open('xb') as stderr:
                child = subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/target_selection_intake.py'),str(params)],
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
                raise TimeoutError('The survey reached its hard deadline')
            for child,lane in jobs:
                if child.poll() not in (None,0):
                    raise RuntimeError(f'{lane.name} exited with {child.returncode}')
            time.sleep(2)
        rows = []
        seen = set(contract['schedule_exclusions'])
        receipt_files = []
        for i,(child,lane) in enumerate(jobs):
            if child.returncode!=0:
                raise RuntimeError(f'{lane.name} exited with {child.returncode}')
            receipt = read_json(lane/'RESULT.json')
            journal = verify(receipt['journal'])
            results = [json.loads(line) for line in journal.read_text(encoding='utf-8').splitlines()]
            if [r['task'] for r in results]!=tasks[i::lanes]:
                raise ValueError('A source lane differs from the fixed intake roster')
            for result in results:
                verify(result['source'])
                trace = result['source_trace_sha256']
                if trace in seen:
                    raise ValueError('Repeated full BO3 across intake')
                seen.add(trace)
            rows.extend(results)
            receipt_files.append(receipt['journal'])
        rows.sort(key=lambda r:r['task']['id'])
        report = STUDY/'SOURCE_INTAKE_RESULT.json'
        atomic_json(report,{'at':utcnow(),'binding':phase['intake_binding'],'source_ledgers':receipt_files,'sources':len(rows),
                            'opportunities':summarize(rows),'root_sampling':[{'task':r['task'],'source':r['source'],
                             'source_trace_sha256':r['source_trace_sha256'],'by_context':r['by_context'],
                             'representative':r['representative'],'representative_eligible_count':r['representative_eligible_count']}
                             for r in rows],'no_candidate_accuracy_or_strength_credit':True})
        row['result'] = ref(report)
        phase['intake_review'] = row['result']
    except Exception as error:
        failure = str(error)
    finally:
        guard.close()
        for child,_ in jobs:
            if child.poll() is None:
                child.wait(timeout=20)
        elapsed = time.monotonic()-started
        receipt = folder/'attempts.json'
        atomic_json(receipt,[{'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,'failure':failure}])
        row['attempt'] = ref(receipt)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=(sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())
            +(verify(row['result']).stat().st_size if 'result' in row else 0))/GIB
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('Owned source survey identity differs from registration')
        state.update(active_job=None,active_run_id=None,last_run_id=name)
        publish(state,phase,'intake_failed' if failure else 'intake_complete','Review source frequency and frozen label quality')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)
    print(row,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    args = parser.parse_args()
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases']['DH6']
        freeze(state,phase) if args.mode=='freeze' else run(state,phase)
