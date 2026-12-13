"""Register and dispatch the pressure value study through the owned CPU runner."""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time
from uuid import uuid4

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]

from pb2_hdd4_artifact_job import execute
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.hs4_register import AUTONOMY, BASE, OWNER, ref, verify
from scripts.hs4_response_dispatch import PRIOR_RUN
from scripts.hs4_run_local import save

VALUE = BASE/'value-20261123'
WORKER = 'scripts/hs4_value_worker.py'
RUNTIME = ('ptcg_lab/hs4_branch_value.py', 'scripts/hs4_value_worker.py', 'scripts/hs4_pressure_probe.py',
           'scripts/hs4_pressure_source.py', 'scripts/hs4_diagnostic.py', 'ptcg_lab/hs4_response_policy.py',
           'ptcg_lab/hs3_hand_reset.py', 'ptcg_lab/hs4_hand_diagnostic.py', 'ptcg_lab/hs4_repaired_prior.py')
LOCK = AUTONOMY/'hs4-controller.lock'
JOB_LOCK = AUTONOMY/'job.lock'
MIB = 2**20


def idle(state):
    if state['controller_thread_id'] != OWNER or state['active_job'] or state['active_run_id'] or JOB_LOCK.exists():
        raise ValueError('The sole HS4 controller has an active job or does not own this project')


def original_archive(run_id):
    run = ROOT/'runs'/run_id
    terminal = read_json(run/'remote-terminal.json')
    handle = read_json(run/'remote-job.json')
    archive = run/'artifacts.zip'
    download = read_json(run/'ARTIFACT_DOWNLOAD.json')
    props = terminal['properties']
    if (not terminal['terminal'] or props['InvocationID'] != handle['invocation_id']
            or props['ExecMainStartTimestampMonotonic'] != handle['start_monotonic']
            or props['Result'] != 'success' or props['ExecMainStatus'] != '0' or download['exit_code']
            or archive.stat().st_size != download['bytes']):
        raise ValueError('Archived owned CPU invocation or transfer differs')
    file = ref(archive)
    if file['sha256'] != download['sha256']:
        raise ValueError('Returned archive bytes differ from their remote identity')
    return {**file, 'bytes':download['bytes']}


def register(goal_created):
    began = time.monotonic()
    avec = AUTONOMY/'policy.json'
    with exclusive(LOCK):
        state, policy = read_json(AUTONOMY/'state.json'), read_json(avec)
        idle(state)
        hs4 = state['forward_phases']['HS4']
        pressure = hs4['pressure']
        if 'value' in hs4 or pressure['status'] != 'closed_holdout_gate_not_met' or pressure['goal']['status'] != 'complete':
            raise ValueError('Latest pressure responder stage has not closed or the study already exists')
        old_result = read_json(verify(pressure['closure']))
        old = read_json(verify(pressure['forward_contract']))
        roster = read_json(verify(old['source_roster']))
        corpus = read_json(verify(old['original_fit_corpus']))['sources']
        old_source = read_json(verify(pressure['source_metrics']))
        old_schedule = read_json(verify(old['fresh_schedule']))
        prior_holdout = read_json(verify(pressure['pholdout_metrics']))
        prior_rows = {row['series_id']:row for row in map(json.loads, verify(prior_holdout['source_journal']).read_bytes().splitlines())}
        tune = read_json(verify(old_source['slot_manifest']))['subjects']
        if len(corpus) != 652 or len(tune) != 224 or old_result['fresh_formal_BO3']:
            raise ValueError('Original training or opened pressure source identity differs')
        old_archive = original_archive(pressure['runs']['source'])
        VALUE.mkdir()

        def bind(row, facts, part, seed):
            out = {k:row[k] for k in ('series_id','replay','opponent_id','candidate_seat','family')}
            out.update(partition=part,actor_seed=seed)
            out.update({f'expected_{key}':facts[key] for key in ('source_SHA256','public_trajectory_SHA256')})
            return out

        subjects = [bind(row,row,'fit',roster['policy_seed']) for row in corpus if row['accepted']]
        subjects += [bind(row,prior_rows[row['series_id']],'tune',old_schedule['policy_seed']) for row in tune]
        development = VALUE/'DEVELOPMENT_SOURCES.json'
        atomic_json(development, {'subjects':subjects,'archives':[*roster['source_archives'],old_archive],
                                  'fit_and_tune_partition':'whole original source BO3'})
        old_exclusions = read_json(verify(old['exclusion_index']))['keys']
        all_keys = set(old_exclusions) | {row[field] for row in [*corpus,*prior_rows.values()]
                                       for field in ('source_SHA256','public_trajectory_SHA256')}
        exclusions = VALUE/'FRESH_EXCLUSIONS.json'
        atomic_json(exclusions, {'keys':sorted(all_keys),'includes_prior_pressure_holdout':pressure['analysis']})
        fresh = VALUE/'FRESH_A_SCHEDULE.json'
        atomic_json(fresh, {**old_schedule,'at':utcnow(),'source_BO3':320,'policy_seed':2026112351,
                            'previous_schedule':old['fresh_schedule'],
                            'opponents':[{**row,'BO3':40} for row in old_schedule['opponents']]})
        auth = VALUE/'AUTHORITY.json'
        atomic_json(auth, {'at':utcnow(),'thread_id':OWNER,'goal_created_unix':goal_created,
                          'user_order':'高压裁判先修分支价值，冻结旧版回应和其余搜索设置，成对终局收益差训练排序，全新独立留出达标后打正式 BO3，预算依实测调整',
                          'scope':'One active owned CPU job, protected final reserves, no changes to champion or old stages',
                          'prior_closed':pressure['closure']})
        target = VALUE/'PROTOCOL.json'
        contract = {k:old[k] for k in ('source_roster','card_metadata','response_model','repair_protocol','base_diagnostic_protocol')}
        contract.update(at=utcnow(),authority=ref(auth),prior_probe=old['probe_result'],prior_closed=pressure['closure'],
                        development_sources=ref(development),exclusion_index=ref(exclusions),fresh_schedule=ref(fresh),
                        runtime_bindings=[ref(ROOT/p) for p in RUNTIME],
                        change='Only the scalar nonterminal short-leaf value. Old globally supervised opponent response from the previous old arm and the remaining selector settings are shared.',
                        estimator='Current factual hand only in an offline terminal bank, unknown draws/prizes resampled. Independent public selection and paired terminal target streams. All legal frozen candidates compared under common worlds and seeds. Public terminal bank is a sensitivity analysis.',
                        selector={'worlds':8,'steps':128,'minimum_edge_exclusive':.025,'minimum_ESS':3,'wall_seconds':1.5},
                        fit={'root_seed':2026112352,'world_seed':2026112353,'seed':2026112354,'epochs':6,'batch_roots':32,
                             'learning_rate':.0005,'minimum_fit_roots':150,'minimum_tune_roots':50,
                             'objective':'Per-root mean SmoothL1 of the difference between HS2-weighted scores and the complete paired terminal mean difference. Bounded zero-initialized residual on nonterminal leaves only.',
                             'selection':'Best of six fixed endpoints by tuning gap MSE, then agreement, then earliest epoch.'},
                        holdout={'sources':320,'root_seed':2026112355,'world_seed':2026112356,'paired_bootstrap_seed':2026112357,
                                 'bootstrap_replicates':20000,'minimum_joint_root_coverage':.8,
                                 'minimum_paired_terminal_coverage':.8,'minimum_disagreement_source_BO3':30,
                                 'minimum_rank_gain':.05,'minimum_rank_gain_CI_lower_exclusive':0.,
                                 'minimum_gap_MSE_improvement_CI_lower_exclusive':0.,'minimum_action_gain_vs_A':.025,
                                 'minimum_action_CI_lower_exclusive':0.,
                                 'ranking':'Average equal-weight candidate pairs within each root. Compare direction on nonzero paired terminal differences with half credit for a tied prediction. Gap MSE includes tied labels. Define direction ties at absolute difference <= 1e-8. No rank credit for partial terminal pairs. Include worst/best censoring bounds for action comparisons.'},
                        formal={**old['formal_if_holdout_passes'],'arms':['frozen_A','old_value_HS2','trained_value_HS2'],
                                'seed':2026112358,'report_gain_vs_old_and_vs_new_rule':False,'report_gain_vs_old_value':True},
                        runtime={'fit_seconds':8500,'source_seconds':8000,'holdout_seconds':6200,
                                 'source_download_seconds':1800,'local_fixture_seconds':300})
        atomic_json(target, contract)
        before = policy['budget']['executed_research_experiments_max']
        reserved = policy['stopping']['new_raw_research_runs_reserved_final']
        next_cap = max(before, state['budget_used']['executed_research_experiments']+reserved+3)
        used = state['budget_used']
        if (used['cpu_job_wall_hours'] + (8500+8000+6200+300)/3600 > policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']
                or used['raw_replay_download_gib']+1 > policy['budget']['raw_replay_download_gib_max']):
            raise ValueError('Pressure value ticket forecast exceeds protected project headroom')
        amendment = VALUE/'BUDGET_AMENDMENT.json'
        atomic_json(amendment, {'at':utcnow(),'authority':ref(auth),'protocol':ref(target),'raw_before':before,'raw_after':next_cap,
                               'new_raws':['paired offline fit','320 fresh frozen-A sources','independent paired holdout'],
                               'CPU_GPU_and_storage_caps_preserved':True,'final_raw_reserve':reserved,
                               'basis':'Prior 224 fresh source and high-pressure holdout observed wall time plus larger fixed cohort and paired all-action target simulation'})
        policy['budget']['executed_research_experiments_max'] = next_cap
        atomic_json(avec,policy)
        hs4['value'] = {'authority':ref(auth),'protocol':ref(target),'budget_amendment':ref(amendment),
                        'status':'fixture_admitted','runs':{},'baseline_budget_used':dict(used),
                        'goal':{'status':'active','thread_id':OWNER,'created_unix':goal_created}}
        used['cpu_job_wall_hours'] += (time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib'] += sum(path.stat().st_size for path in VALUE.iterdir())/2**30
        state.update(current_phase='HS4_VALUE_REGISTERED',next_action='Run a sealed development-only native fixture')
        save(state)
        print(json.dumps({'protocol':ref(target),'fit_BO3':sum(row['partition']=='fit' for row in subjects),
                          'tune_BO3':len(tune),'fresh_BO3':320,'raw_cap':next_cap}),flush=True)


def dispatch(mode, *, family='value', directory=VALUE, worker=WORKER):
    with exclusive(LOCK):
        state, policy = read_json(AUTONOMY/'state.json'), read_json(AUTONOMY/'policy.json')
        idle(state)
        phase = state['forward_phases']['HS4'][family]
        if phase['status'] != mode+'_admitted' or mode in phase['runs']:
            raise ValueError('The requested paired value case is not admitted')
        contract = read_json(verify(phase['protocol']))
        for binding in [phase['authority'],phase['fixture'],*contract['runtime_bindings']]:
            verify(binding)
        roster = read_json(verify(contract['source_roster']))
        fresh = read_json(verify(contract['fresh_schedule']))
        cfg, used = policy['budget'], state['budget_used']
        limit = contract['runtime'][mode+'_seconds']
        if family=='boss' and mode=='development' and phase.get('development_ticket'):
            timing=read_json(verify(phase['development_ticket']))
            if timing['protocol']!=phase['protocol'] or timing['fixture']!=phase['fixture'] or timing['original_seconds']!=limit:
                raise ValueError('Measured Boss ticket does not bind the frozen study and native fixture')
            limit=timing['prospective_seconds']
        growth = ((3072 if family=='attack' else 1536) if mode=='source' else 384)*MIB
        if (used['cpu_job_wall_hours']+limit/3600 > cfg['cpu_job_wall_hours_max']-cfg['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1 > cfg['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
                or used['new_workspace_artifacts_gib']+growth/2**30 > cfg['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free < cfg['disk_free_gib_min']*2**30+growth):
            raise ValueError('The value case exceeds protected resources')
        began = time.monotonic()
        deadline = time.time()+limit
        run_id = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs4-{family}-{mode}_'+uuid4().hex[:6]
        run = ROOT/'runs'/run_id
        run.mkdir()
        case = f'HS4_{family}_{mode}'
        output = (directory/run_id).relative_to(ROOT).as_posix()
        profile = read_json(ROOT/'runs'/PRIOR_RUN/'HS4_DIAGNOSTIC_STORAGE.json')
        profile.update(authority=phase['authority'],authority_canonical_sha256=sha256(json.dumps(phase['authority'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                       allowed_cases=[case],scope=f'Owned HS4 {family} CPU case, original numeric storage ceiling')
        if family=='attack' and phase.get('server_storage_boundary'):
            storage=read_json(verify(phase['server_storage_boundary']))
            if (storage['authority']!=phase['authority'] or storage['project_root']!=ACTIVE
                    or storage['base_profile_SHA256']!=profile['base_profile_canonical_sha256']
                    or storage['old_server_ceiling_bytes']!=profile['hard_max_bytes']
                    or storage['physical_free_reserve_bytes']!=profile['free_reserve_bytes']
                    or case not in storage['cases']):
                raise ValueError('Attack-only server storage adjustment does not bind this case')
            profile.update(hard_max_bytes=storage['new_server_ceiling_bytes'],
                           storage_amendment=phase['server_storage_boundary'],
                           scope='Owned HS4 attack-only CPU storage amendment; physical reserve unchanged')
        profile_path = run/f'HS4_{family.upper()}_STORAGE.json'
        atomic_json(profile_path,profile)
        phase['diagnostic_storage_profile'] = ref(profile_path)
        files = {f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
        names = [worker,'scripts/hs4_pressure_probe.py','scripts/hs4_pressure_source.py','scripts/hs4_report.py',
                 'scripts/hs4_diagnostic.py','scripts/hs4_diagnostic_worker.py','scripts/hs4_register.py','scripts/hs4_response_fit.py']
        files.update({name:ROOT/name for name in names})
        refs = [phase['authority'],phase['protocol'],contract['source_roster'],contract['fresh_schedule'],contract['card_metadata']]
        if mode != 'source':
            refs.extend([contract[key] for key in ('response_model','repair_protocol','base_diagnostic_protocol','exclusion_index')])
            refs.extend([roster[key] for key in ('HS3_search_schedule','HS2_predictor','linux_native')])
        specs = [fresh['A'],*(row['policy'] for row in fresh['opponents'])] if mode=='source' else [roster['A']]
        for spec in specs:
            refs.extend({'path':spec['path']+'/'+name,'sha256':digest} for name,digest in spec['files'].items())
        params = {'case':case,'forward_phase':'HS4','compute_kind':'cpu','CPU_cores':2 if mode=='source' else 1,
                  'project_root':ACTIVE,'project_id':PROJECT,'job_seconds_max':limit,
                  'work_deadline_unix':deadline-(contract['runtime']['source_download_seconds']+300 if mode=='source' else 600),
                  'download_seconds_max':contract['runtime']['source_download_seconds'] if mode=='source' else 550,
                  'poll_seconds':30,'reserved_future_bytes':growth,'total_staging_growth_bytes':growth,
                  'artifact_bytes_max':((1536 if family=='attack' else 1024) if mode=='source' else 128)*MIB,
                  'output':output,'hs1_storage_profile':profile,
                  'response_protocol':phase['protocol'],'fresh_schedule':contract['fresh_schedule']}
        if mode=='fit':
            development = read_json(verify(contract['development_sources']))
            refs.append(contract['development_sources'])
            params['archive_references'] = development['archives']
        if mode=='development' and family=='boss':
            development = read_json(verify(contract['development_sources']))
            refs.extend(contract[name] for name in ('development_sources','factual_journal','deck'))
            params['archive_references'] = [development['archive']]
        if mode=='development' and family=='retaliation':
            refs.append(contract['development_sources'])
            development = read_json(verify(contract['development_sources']))
            params['archive_references'] = development['archives']
        if mode=='development' and family=='losses':
            refs.append(contract['paired_sources'])
            development = read_json(verify(contract['paired_sources']))
            params['archive_references'] = development['archives']
            files['scripts/hs4_boss_worker.py'] = ROOT/'scripts/hs4_boss_worker.py'
        if mode=='holdout':
            metrics = read_json(verify(phase['source_metrics']))
            params.update(fresh_slot_manifest=metrics['slot_manifest'],archive_references=[phase['fresh_source_archive']])
            refs.append(params['fresh_slot_manifest'])
            if family=='value':
                selected = read_json(verify(phase['fit_metrics']))
                params.update(selected_checkpoint=selected['selected']['checkpoint'],fit_corpus=selected['corpus'])
                refs.extend(params[name] for name in ('selected_checkpoint','fit_corpus'))
            elif family=='combo':
                refs.extend(contract[name] for name in ('new_responder','new_value'))
            elif family=='attack':
                files['scripts/hs4_boss_worker.py'] = ROOT/'scripts/hs4_boss_worker.py'
                admission=read_json(verify(phase['paired_admission']))
                if (admission['protocol']!=phase['protocol'] or admission['full_exclusions']!=phase['full_exclusions']
                        or admission['source_archive']!=phase['fresh_source_archive']
                        or admission['source_manifest']!=params['fresh_slot_manifest']):
                    raise ValueError('Attack scoring inputs differ from the fixed admission')
                for binding in admission['runtime_bindings']:
                    verify(binding)
                params['attack_full_exclusions']=phase['full_exclusions']
                refs.append(params['attack_full_exclusions'])
            elif family=='boss':
                names = ['scripts/hs4_boss_inventory.py','scripts/hs4_run_local.py','scripts/hs4_value_control.py',
                         'scripts/hs4_response_dispatch.py','scripts/pb2_hdd4_artifact_job.py','scripts/pb2_remote_transport.py',
                         'scripts/ptcg_ssh_transfer.py']
                files.update({name:ROOT/name for name in names})
        files.update({binding['path']:verify(binding) for binding in refs})
        cache_ids = [PRIOR_RUN,'20261122T041111Z_ac1-eval_A_2bbe6c','20261123T043204Z_hs4-pressure-holdout_eb792c']
        cache = [{'run_id':ident,'file_map':[item for item in read_json(ROOT/'runs'/ident/'SOURCE_INPUTS.json')['files']
                                            if item['path'] in files]} for ident in cache_ids]
        identity = {'run_id':run_id,'pid':os.getpid(),'created':psutil.Process().create_time(),
                    'compute_kind':'cpu','limit_seconds':limit,'job_kind':case}
        os.environ['PTCG_PB2_DEADLINE'] = str(deadline)
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        atomic_json(run/'REGISTRATION.json', {'at':utcnow(),'identity':identity,'deadline_unix':deadline,
                    'protocol':phase['protocol'],'authority':phase['authority'],'output':output,'source_worker':ref(ROOT/worker)})
        phase['runs'][mode] = run_id
        phase['status'] = mode+'_active'
        used['executed_research_experiments'] += 1
        state['research_stage']['regular_raw_runs'] += 1
        stage = f'HS4_{family.upper()}_{mode.upper()}'
        state.update(active_job=identity,active_run_id=run_id,current_phase=stage,next_action='Observe the registered pressure case')
        save(state)
        print(json.dumps(identity),flush=True)
        try:
            config = read_json(ROOT/'configs/ac1-native-ppo-003.json')
            execute(ROOT,run,config,params,files,worker,[output],cache)
        except Exception as exc:
            atomic_json(run/'CONTROL_ERROR.json',{'at':utcnow(),'error':str(exc),'type':type(exc).__name__,
                        'needs_verified_terminal_reconciliation':True})
            raise
        elapsed = time.monotonic()-began
        attempts = run/'attempts.json'
        atomic_json(attempts,[{'attempt':1,'result':'completed','counted_execution_seconds':elapsed,'GPU_seconds':0}])
        used['cpu_job_wall_hours'] += elapsed/3600
        used['new_workspace_artifacts_gib'] += sum(f.stat().st_size for folder in (run,ROOT/output) for f in folder.rglob('*') if f.is_file())/2**30
        phase.update(status=mode+'_archived',**{mode+'_metrics':ref(run/'metrics.json'),mode+'_attempt':ref(attempts)})
        state.update(active_job=None,active_run_id=None,last_run_id=run_id,current_phase=stage+'_ARCHIVED',
                     next_action='Proceed to the next registered value gate')
        save(state)
        if read_json(JOB_LOCK) != identity:
            raise ValueError('Value job lock changed before terminal archival')
        JOB_LOCK.unlink()
        print(json.dumps({'mode':mode,'run_id':run_id,'counted_CPU_seconds':elapsed}),flush=True)


def advance(family='value'):
    with exclusive(LOCK):
        state = read_json(AUTONOMY/'state.json')
        idle(state)
        phase = state['forward_phases']['HS4'][family]
        contract = read_json(verify(phase['protocol']))
        if phase['status']=='fit_archived':
            result = read_json(verify(phase['fit_metrics']))
            verify(result['selected']['checkpoint'])
            verify(result['corpus'])
            if not result['cold_reload_exact'] or not result['optimizer_steps'] or result['fresh_holdout_reads']:
                raise ValueError('The paired value model is not sealed before independent source generation')
            phase.update(status='source_admitted', analysis_runtime=ref(ROOT/'scripts/hs4_value_report.py'))
        elif phase['status']=='source_archived':
            metrics = read_json(verify(phase['source_metrics']))
            manifest = read_json(verify(metrics['slot_manifest']))
            fresh = read_json(verify(contract['fresh_schedule']))
            schedule = {(row['opponent_id'],seat):row['BO3']//2 for row in fresh['opponents'] for seat in (0,1)}
            subjects = manifest['subjects']
            found = Counter((row['opponent_id'],row['candidate_seat']) for row in subjects)
            if (not metrics['fresh_sources_only'] or metrics['formal_BO3'] or not manifest['all_episodes_verified_normal_complete']
                    or manifest['schedule'] != contract['fresh_schedule'] or metrics['schedule'] != contract['fresh_schedule']
                    or len(subjects)!=fresh['source_BO3'] or found!=schedule
                    or {row['series_id'] for row in subjects}!=set(range(fresh['source_BO3']))):
                raise ValueError('New source roster has incorrect identities or seat allocation')
            archive = original_archive(phase['runs']['source'])
            state['budget_used']['raw_replay_download_gib'] += archive['bytes']/2**30
            phase.update(status='holdout_admitted',fresh_source_archive=archive)
        else:
            raise ValueError('No verified case can advance')
        state.update(current_phase=f'HS4_{family.upper()}_'+phase['status'].upper(),next_action='Launch the admitted controlled CPU case')
        save(state)
        print(phase['status'],flush=True)


def reconcile_source_startup():
    """Close the exact failed zero-source attempt and admit one package repair."""
    with exclusive(LOCK):
        state, policy = (read_json(AUTONOMY/f'{name}.json') for name in ('state','policy'))
        phase = state['forward_phases']['HS4']['value']
        run_id = phase['runs']['source']
        run = ROOT/'runs'/run_id
        identity = read_json(JOB_LOCK)
        registration = read_json(run/'REGISTRATION.json')
        failure = read_json(run/'CONTROL_ERROR.json')
        boundary = read_json(run/'FAILED_SOURCE_BOUNDARY.json')
        pinned = read_json(verify(phase['protocol']))
        package = read_json(run/'SOURCE_INPUTS.json')
        prior = read_json(ROOT/'runs'/state['forward_phases']['HS4']['pressure']['runs']['source']/'SOURCE_INPUTS.json')
        metadata = pinned['card_metadata']
        verify(metadata)
        old_manifest = any(row['path']==metadata['path'] and row['sha256']==metadata['sha256'] for row in prior['files'])
        failure_kind = all(not row['valid_source'] and any('FileNotFoundError' in error and metadata['path'] in error
                          for error in row.get('agent_errors',[])) for row in boundary['slots'])
        if (state['controller_thread_id']!=OWNER or phase['status']!='source_active' or phase.get('source_packaging_repair')
                or identity!=state['active_job'] or identity!=registration['identity'] or state['active_run_id']!=run_id
                or boundary['terminal']!=read_json(run/'remote-terminal.json')['properties'] or boundary['terminal']['ControlGroup']
                or boundary['terminal']['ActiveState']!='failed' or not boundary['slots'] or not failure_kind
                or boundary['series_journal_exists'] or boundary['archive_exists'] or not old_manifest
                or any(row['path']==metadata['path'] for row in package['files'])):
            raise ValueError('The sole admitted zero-source package recovery does not match the verified failure')
        try:
            local = psutil.Process(identity['pid'])
            if local.create_time()==identity['created'] and local.is_running():
                raise ValueError('Original launcher still owns the attempt')
        except psutil.NoSuchProcess:
            pass
        elapsed = (datetime.fromisoformat(failure['at'])-datetime.fromisoformat(registration['at'])).total_seconds()
        if not 0<elapsed<identity['limit_seconds']:
            raise ValueError('Invalid original failed start accounting')
        attempts = run/'attempts.json'
        atomic_json(attempts,[{'attempt':1,'result':'failed_package_omission_zero_valid_BO3',
                              'counted_execution_seconds':elapsed,'GPU_seconds':0,'boundary':ref(run/'FAILED_SOURCE_BOUNDARY.json')}])
        limit = policy['budget']['executed_research_experiments_max']
        repair = VALUE/'SOURCE_PACKAGE_REPAIR.json'
        atomic_json(repair,{'at':utcnow(),'protocol':phase['protocol'],'failed_run':run_id,'failed_attempt':ref(attempts),
            'restored_exact_dependency':metadata,'identical_previously_accepted_manifest':True,
            'valid_series_in_failed_run':0,'source_schedule':pinned['fresh_schedule'],'fit_metrics':phase['fit_metrics'],
            'raw_cap_before':limit,'raw_cap_after':limit+1,'final_reserves_preserved':True})
        policy['budget']['executed_research_experiments_max'] = limit+1
        atomic_json(AUTONOMY/'policy.json',policy)
        phase['failed_runs'] = {'source_packaging':run_id}
        del phase['runs']['source']
        phase.update(status='source_admitted',source_packaging_repair=ref(repair))
        state['budget_used']['cpu_job_wall_hours'] += elapsed/3600
        state['budget_used']['new_workspace_artifacts_gib'] += (sum(p.stat().st_size for p in run.rglob('*') if p.is_file())+repair.stat().st_size)/2**30
        state.update(active_job=None,active_run_id=None,last_run_id=run_id,current_phase='HS4_VALUE_SOURCE_REPAIR_ADMITTED',
                     next_action='Rerun the frozen source contract with the original card catalog packaged')
        save(state)
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('Original source job lock changed before recovery')
        JOB_LOCK.unlink()
        print(json.dumps({'failed_CPU_seconds':elapsed,'repair':ref(repair)}),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('register','fit','source','holdout','advance','reconcile-source-startup'))
    ap.add_argument('--goal-created',type=int)
    args = ap.parse_args()
    if args.mode=='register':
        if not args.goal_created:
            ap.error('The active thread Goal creation timestamp is required')
        register(args.goal_created)
    elif args.mode=='advance':
        advance()
    elif args.mode=='reconcile-source-startup':
        reconcile_source_startup()
    else:
        dispatch(args.mode)
