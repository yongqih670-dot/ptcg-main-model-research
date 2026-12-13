"""Supplement independent terminal pairs and retest the already frozen C+ gate."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
import json
import math
import os
import shutil
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
import psutil
import torch

from ptcg_lab import evaluate
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs3_advantage_gate import AdvantageGate
from ptcg_lab.hs3_hand_reset import paired_native_engine
from ptcg_lab.hs2_predictor import load
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs3_cplus_prepare import AUTONOMY, BASE, LOCK, OLD, PHASE, TICKET, make_labels, read_paired_journal, ref, save, verify
from scripts.hs3_cplus_train import admission_at_coverage, terminal_reliable


RETEST=BASE/'terminal-retest-20261122'
PROTOCOL=RETEST/'TERMINAL_RETEST_PROTOCOL.json'
JOURNAL=RETEST/'TERMINAL_PAIRS.jsonl'
RESULT=RETEST/'OFFLINE_GATE_RETEST.json'


def load_config(state):
    config=read_json(PROTOCOL)
    phase=state['forward_phases'][PHASE]
    if 'retest_reserve' not in phase:
        return config
    binding=phase['retest_reserve']
    amendment=read_json(verify(binding))
    assert amendment['parent_protocol']==ref(PROTOCOL) and amendment['authority']==config['authority']
    assert amendment['fixed_gate']==config['fixed_gate'] and amendment['uses_structure_counts_only']
    schedule=config['fresh_source_schedule']+amendment['additional_source_schedule']
    assert len(schedule)==amendment['total_fresh_source_ceiling']==1600
    return {**config,'fresh_source_schedule':schedule,'reserve_amendment':binding,
            'pressure_candidates_per_turn':amendment['pressure_candidates_per_turn']}


def validate_protocol(state, config):
    phase=state['forward_phases'][PHASE]
    assert phase['retest_protocol']==ref(PROTOCOL) and phase['retest_authority']==config['authority']
    assert phase['offline_gate']==config['old_offline_report'] and not read_json(verify(config['old_offline_report']))['passed']
    prior=read_json(verify(config['initial_protocol']))
    authority=read_json(verify(config['authority']))
    rules=read_json(verify(config['old_offline_rules']))
    verify(config['fixed_gate']); verify(rules['fit_code'])
    assert authority['fixed_endpoint']==config['fixed_gate'] and config['original_gate_and_threshold_stay_frozen']
    assert authority['controller_thread_id']==state['controller_thread_id']
    expected=1600 if 'reserve_amendment' in config else 384
    assert len(config['archived_sources'])==112 and len(config['fresh_source_schedule'])==expected
    train_and_cal={x['deck_sha256'] for x in prior['development_roster'] if x['split']!='test'}
    old_replays={x['replay']['sha256'] for x in prior['development_roster']}
    assert not train_and_cal.intersection(config['held_out_deck_hashes'])
    assert not old_replays.intersection(x['replay']['sha256'] for x in config['archived_sources'])
    assert set(config['held_out_deck_hashes'])=={x['deck_sha256'] for x in (*config['archived_sources'],*config['fresh_source_schedule'])}


def admit(state):
    assert not state['active_run_id'] and not LOCK.exists()
    assert not RESULT.exists()
    h=state['forward_phases'][PHASE]
    p=read_json(AUTONOMY/'policy.json'); budget=p['budget']; used=state['budget_used']
    minimum_raw=used['executed_research_experiments']+7
    minimum_cpu=math.ceil(used['cpu_job_wall_hours']+TICKET/3600+budget['cpu_job_wall_hours_reserved_final'])
    growth=3*2**30
    minimum_local=math.ceil(used['new_workspace_artifacts_gib']+growth/2**30)
    assert shutil.disk_usage(ROOT).free>=growth+20*2**30
    requested={'executed_research_experiments_max':minimum_raw,'cpu_job_wall_hours_max':minimum_cpu,
               'new_workspace_artifacts_gib_max':minimum_local}
    old={k:budget[k] for k in requested}; new={k:max(old[k],v) for k,v in requested.items()}
    if old!=new:
        path=RETEST/f'RETEST_BUDGET_{time.time_ns()}.json'
        atomic_json(path,{'at':utcnow(),'authority':h['retest_authority'],'old':old,'new':new,
                    'approved_scope':'One bounded terminal-pair acquisition and verification ticket',
                    'protected_GPU_CPU_raw':[8,12,6],'local_projected_growth_bytes':growth})
        h.setdefault('retest_budget_receipts',[]).append(ref(path))
        budget.update(new); atomic_json(AUTONOMY/'policy.json',p)
    run=ROOT/'runs'/(time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs3-cplus-retest_'+uuid.uuid4().hex[:6])
    run.mkdir(); deadline=time.time()+TICKET
    owner={'run_id':run.name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':TICKET}
    with LOCK.open('x',encoding='utf-8') as stream:
        json.dump(owner,stream)
    atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'deadline_unix':deadline,'owner':owner,
                'protocol':h['retest_protocol'],'authority':h['retest_authority'],'code':ref(Path(__file__))})
    h.update(retest_run=run.name,status='terminal_retest_collecting')
    h.setdefault('retest_run_ids',[])
    if run.name not in h['retest_run_ids']:
        h['retest_run_ids'].append(run.name)
    used['executed_research_experiments']+=1; state['research_stage']['regular_raw_runs']+=1
    state.update(current_phase='HS3_CPLUS_TERMINAL_RETEST',active_run_id=run.name,active_job=owner,
                 next_action='Acquire comparable terminal pairs from the independent source roster.')
    save(state)
    return run,deadline,0.


def attach(state):
    from scripts.pf1_eval_reattach import assert_exited

    h=state['forward_phases'][PHASE]; old=read_json(LOCK); rid=h['retest_run']
    assert rid==old['run_id']==state['active_run_id'] and state['active_job']==old
    assert '_hs3-cplus-retest_' in rid
    if rid not in h.setdefault('retest_run_ids',[]):
        h['retest_run_ids'].append(rid)
    assert_exited(old)
    run=ROOT/'runs'/rid; reg=read_json(run/'REGISTRATION.json')
    assert reg['protocol']==h['retest_protocol'] and reg['authority']==h['retest_authority']
    assert not (run/'attempts.json').exists()
    elapsed=min(time.time(),reg['deadline_unix'])-datetime.fromisoformat(reg['at']).timestamp()
    if time.time()+180>=reg['deadline_unix'] and not RESULT.exists():
        atomic_json(run/'attempts.json',[{'attempt':1,'result':'expired_before_reconnection','counted_execution_seconds':elapsed,
                                       'original_exit_unknown':True,'journal_retained':True}])
        state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        state.update(active_run_id=None,active_job=None); save(state); LOCK.unlink()
        return admit(state)
    owner={**old,'pid':os.getpid(),'created':psutil.Process().create_time()}
    atomic_json(run/f'REATTACH_{time.time_ns()}.json',{'at':utcnow(),'previous':old,'current':owner,
                'existing_source_groups':len(read_paired_journal(recover_tail=True,path=JOURNAL)),
                'original_deadline_unix':reg['deadline_unix']})
    atomic_json(LOCK,owner); state['active_job']=owner; save(state)
    return run,reg['deadline_unix'],elapsed


def evidence(committed):
    groups=[r for r in committed if r['labels']]
    return {'paired_terminal_roots':sum(len(r['labels']) for r in groups),'source_BO3':len(groups),
            'pressure_Judge_roots':sum(x['high_pressure_Judge'] for r in groups for x in r['labels']),
            'pressure_Judge_source_BO3':sum(any(x['high_pressure_Judge'] for x in r['labels']) for r in groups)}


def fresh_episode(subject, config, schedule, make, output, old_design):
    sid=subject['series_id']; seat=subject['seat']; opp=subject['opponent_id']
    row_path=output/'results'/f'{sid:05}.json'
    replay=output/f'episode-{sid:05}.json.gz'
    if row_path.exists():
        row=read_json(row_path)
    elif replay.exists():
        return None,{'incomplete_existing_source_episode':1}
    else:
        opponent=schedule['opponents'][opp]['policy']; candidate=old_design['D_original']
        cfg={'candidate':candidate,'reference':opponent,'policy_seed':config['fresh_source_policy_seed'],
             'cell_id':f'{candidate["id"]}__{opp}','reference_process_isolation':True,'save_all_replays':True,
             'PF1_stream_replay':True}
        row=evaluate.play_series(make,cfg,sid,output)
    assert row['series_id']==sid and row['candidate_seat']==seat and row['names'][1-seat]==opp
    if row['result']=='error' or row['statuses']!=['DONE','DONE'] or row['policy_invalid_count'] or row['internal_random_fallback_count']:
        return None,{'unreliable_development_source_retained':1}
    assert subject['policy_seed']==config['fresh_source_policy_seed']+2*sid+seat
    assert row['identities'][seat]['model_sha256']==old_design['D_original']['model_sha256']
    return {**subject,'replay':ref(replay)},{}


def init_source_worker(config, deadline):
    global _worker
    torch.set_num_threads(1)
    prior=read_json(verify(config['initial_protocol'])); old_design=read_json(verify(prior['old_design']))
    schedule=read_json(verify(config['old_schedules']))
    native=OLD/'dev-native/hs3_pair.dll'
    assert ref(native)['sha256']==read_json(OLD/'EXPANDED_DEVELOPMENT_PAIRED_GRID.json')['native_library_sha256']
    spec={**schedule['policies']['C'],'paired_library':ref(native)}
    predictor=load(verify(spec['predictor'])); engine=paired_native_engine(native.resolve())
    _worker={'config':config,'deadline':deadline,'spec':spec,'predictor':predictor,'engine':engine,
             'schedule':schedule,'old_design':old_design,'make':None}


def acquire_source(source):
    w=_worker
    config=w['config']
    missing={}
    output=RETEST/'independent-native-sources'
    if source['kind']=='fresh_holdout_source':
        if w['make'] is None:
            output.mkdir(exist_ok=True)
            w['make']=evaluate.load_official(output,f'-terminal-retest-{os.getpid()}')
        subject,missing=fresh_episode(source,config,w['schedule'],w['make'],output,w['old_design'])
    else:
        subject=source
    labels=[]; parity=0
    if subject is not None:
        labels,missing,parity=make_labels(subject,config['max_reliable_roots_per_source'],w['spec'],config,w['engine'],w['predictor'],w['deadline'])
        assert all(x['eligible'] and terminal_reliable(x) and x['split']=='test' and x['terminal_label'] is not None for x in labels)
    identity=subject['replay']['sha256'] if subject is not None else f'unusable-{source["series_id"]}'
    return {'kind':source['kind'],'series_id':source['series_id'],'source_BO3':identity,'labels':labels,
            'replay':subject['replay'] if subject is not None else None,'excluded':dict(missing),'action_parity':parity}


def collect_pairs(run, config, deadline):
    prior=read_json(verify(config['initial_protocol']))
    committed=read_paired_journal(recover_tail=True,path=JOURNAL)
    all_sources=(*config['archived_sources'],*config['fresh_source_schedule'])
    by_id={r['series_id']:r for r in all_sources}
    assert len(by_id)==len(all_sources)
    assert all(r['series_id'] in by_id and r['kind']==by_id[r['series_id']]['kind'] for r in committed)
    used={r['series_id'] for r in committed}
    old_hashes={x['replay']['sha256'] for x in prior['development_roster']}
    seen_hashes={r['source_BO3'] for r in committed if r.get('replay')}
    excluded=Counter()
    for row in committed:
        excluded.update(row['excluded'])
    goals=config['finish_evidence_only_when']
    archived=len(config['archived_sources'])
    pending=[source for source in all_sources if source['series_id'] not in used]
    workers=3 if psutil.virtual_memory().available>=8*2**30 else 1
    atomic_json(run/f'LOCAL_SOURCE_PARALLELISM_{time.time_ns()}.json',{'at':utcnow(),'workers':workers,
                'single_controller':True,'publication_order':'frozen source order','outcome_inspection':False})
    with ProcessPoolExecutor(max_workers=workers,initializer=init_source_worker,initargs=(config,deadline)) as pool:
        for start in range(0,len(pending),workers):
            if time.time()+180>=deadline:
                break
            counts=evidence(committed)
            if len(used)>=archived and all(counts[k]>=v for k,v in goals.items()):
                break
            for item in pool.map(acquire_source,pending[start:start+workers]):
                if item['replay']:
                    digest=item['source_BO3']
                    assert digest not in old_hashes and digest not in seen_hashes
                    seen_hashes.add(digest)
                append_series(JOURNAL,item); committed.append(item); used.add(item['series_id']); excluded.update(item['excluded'])
                status={'at':utcnow(),'finished_independent_source_BO3':len(committed),'structural_evidence':evidence(committed),
                        'target':goals,'excluded':dict(excluded),'fresh_source_rows_used':sum(r['kind']=='fresh_holdout_source' for r in committed),
                        'original_gate_unmodified':True,'outcome_scores_opened_for_admission':False}
                atomic_json(run/'progress.json',status)
                if len(committed)==1 or len(committed)%12==0:
                    print(json.dumps(status),flush=True)
            if shutil.disk_usage(ROOT).free<20*2**30+64*2**20:
                raise RuntimeError('Existing local physical reserve reached')
    return committed


def assess(config, committed):
    gate=AdvantageGate(torch.load(verify(config['fixed_gate']),weights_only=True,map_location='cpu'))
    rows=[r for group in committed for r in group['labels']]
    assert len({(r['source_BO3'],r['step']) for r in rows})==len(rows)
    for group in committed:
        if group['replay']:
            verify(group['replay'])
    scores=[gate.score(r['x']) for r in rows]
    stats=admission_at_coverage(rows,scores,np.random.default_rng(config['bootstrap_seed']),config['bootstrap_replicates'])
    actual=[r for r,x in zip(rows,scores) if x>gate.threshold]
    result={'at':utcnow(),'passed':stats['passed'],'frozen_endpoint_verified':True,'gate':config['fixed_gate'],
            'protocol':ref(PROTOCOL),'dataset':ref(JOURNAL) if JOURNAL.exists() else None,'heldout_equal_coverage':stats,
            'structural_evidence':evidence(committed),'old_offline_report':config['old_offline_report'],
            'reserve_amendment':config.get('reserve_amendment'),
            'source_counts':dict(Counter(r['kind'] for r in committed)),
            'frozen_original_threshold':gate.threshold,'frozen_threshold_admissions':len(actual),
            'frozen_threshold_mean_paired_advantage':float(np.mean([r['terminal_label'] for r in actual])) if actual else None,
            'training_updates':0,'formal_BO3_collected':0,'only_native_paired_terminal_results_as_test_targets':True}
    atomic_json(RESULT,result)
    print(json.dumps(result),flush=True)
    return result


def run_ticket(resume):
    with exclusive(RETEST/'controller.lock'):
        state=read_json(AUTONOMY/'state.json'); config=load_config(state); validate_protocol(state,config)
        run,deadline,prior=attach(state) if resume else admit(state)
        began=time.monotonic(); phase=state['forward_phases'][PHASE]; status='terminal_retest_failed'
        try:
            if RESULT.exists():
                result=read_json(RESULT)
                assert result['protocol']==ref(PROTOCOL) and result['gate']==config['fixed_gate']
                assert result.get('reserve_amendment')==config.get('reserve_amendment')
            else:
                committed=collect_pairs(run,config,deadline)
                goals=config['finish_evidence_only_when']; counts=evidence(committed)
                room=time.time()+180<deadline
                exhausted=len(committed)==len(config['archived_sources'])+len(config['fresh_source_schedule'])
                if not (room or exhausted or all(counts[k]>=v for k,v in goals.items())):
                    status='terminal_retest_needs_next_ticket'
                    result=None
                else:
                    result=assess(config,committed)
            if result is not None:
                phase['retest_gate']=ref(RESULT)
                status='retest_offline_passed' if result['passed'] else 'retest_offline_not_passed'
        except TimeoutError:
            if time.time()<deadline:
                raise
            status='terminal_retest_needs_next_ticket'
        finally:
            seconds=prior+time.monotonic()-began
            atomic_json(run/'attempts.json',[{'attempt':1,'result':status,'counted_execution_seconds':seconds}])
            state['budget_used']['cpu_job_wall_hours']+=seconds/3600
            total_bytes=sum(p.stat().st_size for p in RETEST.rglob('*') if p.is_file())
            raw_ids=set(phase.get('retest_run_ids',[]))|{run.name}
            total_bytes+=sum(p.stat().st_size for rid in raw_ids for p in (ROOT/'runs'/rid).rglob('*') if p.is_file())
            already=phase.get('retest_bytes_accounted',0)
            state['budget_used']['new_workspace_artifacts_gib']+=max(0,total_bytes-already)/2**30
            phase['retest_bytes_accounted']=max(total_bytes,already)
            phase['status']=status
            state.update(active_run_id=None,active_job=None,current_phase='HS3_CPLUS_'+status.removeprefix('retest_').upper(),
                         next_action='Begin the frozen fresh A/C/C+ evaluation.' if status=='retest_offline_passed' else
                         'Retain the independent retest and current admission status.')
            save(state)
            assert read_json(LOCK)['run_id']==run.name
            LOCK.unlink()
    return status


def main():
    torch.set_num_threads(1)
    if sys.argv[1:] not in ([],['--resume']):
        raise SystemExit('Usage: hs3_cplus_retest.py [--resume]')
    status=run_ticket(bool(sys.argv[1:]))
    while status=='terminal_retest_needs_next_ticket':
        status=run_ticket(False)
    if status=='retest_offline_passed':
        from scripts.hs3_cplus_evaluate import evaluate_all
        evaluate_all()


if __name__=='__main__':
    main()
