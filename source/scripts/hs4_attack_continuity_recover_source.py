"""Continue the fixed source schedule after two opponent IPC failures."""
from math import ceil
from pathlib import Path
import json
import shutil
import subprocess
import sys
import time
from uuid import uuid4
from zipfile import ZIP_STORED, ZipFile

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab import evaluate
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_attack_continuity_control import STUDY, load, publish
from scripts.hs4_attack_follow_validate_worker import progress
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK, LOCK


def source_spec(schedule, workers=2):
    return {'matchups': [{'candidate': schedule['A'], 'reference': r['policy'], 'cell_id': r['opponent_id'],
                          'series_count': r['BO3'], 'family': r['family']} for r in schedule['opponents']],
            'series_count': schedule['source_BO3'], 'policy_seed': schedule['policy_seed'], 'workers': workers,
            'save_all_replays': True, 'reference_process_isolation': True, 'PF1_stream_replay': True}


def inspect_row(spec, row, folder):
    i = row['series_id']
    cell = evaluate.series_config(spec, i)
    seat = i % 2
    episode = folder/f'episode-{i:05d}.json.gz'
    if (row['candidate_seat'] != seat or row['cell_id'] != cell['cell_id'] or row['names'][seat] != cell['candidate']['id']
            or row['names'][1-seat] != cell['reference']['id'] or not episode.is_file()):
        raise ValueError(f'Source identity or replay missing for {i}')
    if (row['statuses']==['DONE','DONE'] and row['result'] in ('win','loss','draw')
            and not row['policy_invalid_count'] and not row['internal_random_fallback_count']):
        return {'series_id':i, 'candidate_seat':seat, 'opponent_id':cell['cell_id'], 'family':cell['family'],
                'replay':episode.relative_to(ROOT).as_posix()}
    logs = folder/f'agent-logs-{i:05d}.json'
    stderr = [step[1-seat]['stderr'] for step in read_json(logs)
              if len(step)>1-seat and step[1-seat] and step[1-seat].get('stderr')]
    if (row['statuses'][seat]=='DONE' and row['statuses'][1-seat]=='ERROR' and row['policy_invalid_count']==1
            and not row['internal_random_fallback_count'] and not row['error'] and len(stderr)==1
            and 'isolated_policy.py' in stderr[0] and 'multiprocessing' in stderr[0]
            and any(marker in stderr[0].splitlines()[-1] for marker in ('BrokenPipeError:', 'EOFError'))):
        return None
    raise ValueError(f'Source {i} did not complete and has no authorized transport repair')


def stage_row(folder, i):
    return folder/'results'/f'{i:05d}.json'


def recover(parameter):
    params=read_json(parameter); run=parameter.parent
    order=read_json(verify(params['order']))
    for item in order['runtime']:
        verify(item)
    cfg=read_json(verify(params['protocol']))
    spec=source_spec(read_json(verify(cfg['development_schedule'])))
    inventory=read_json(verify(order['original_inventory']))
    subject={}; journal=run/'SOURCE_JOURNAL.jsonl'; known_failures=set(order['original_transport_slots'])
    failures=[]

    def check():
        if time.time()>=params['deadline']-75:
            raise TimeoutError('Fixed source recovery time reserve')
        if shutil.disk_usage(ROOT).free<order['physical_reserve_bytes']:
            raise OSError('Fixed source recovery physical reserve')

    def retain(row, folder, origin):
        i=row['series_id']; inspected=inspect_row(spec,row,folder)
        if inspected is None:
            bad={'slot':i,'origin':origin,'row':ref(stage_row(folder,i)),
                 'logs':ref(folder/f'agent-logs-{i:05d}.json'), 'replay':ref(folder/f'episode-{i:05d}.json.gz')}
            failures.append(bad); append_series(run/'TRANSPORT_FAILURES.jsonl',bad)
            return False
        if i in subject:
            raise ValueError('Source recovery would displace a completed slot')
        subject[i]=inspected
        append_series(journal,row)
        if len(subject)%16==0 or len(subject)==spec['series_count']:
            progress(run,'fresh_complete_BO3_recovery',done=len(subject),target=spec['series_count'],
                     transport_failures=len(failures),paired_scores_read=0)
        return True

    for source in inventory['accepted']:
        check(); data=verify(source['row']); replay=verify(source['replay'])
        if data.parent.parent!=replay.parent or not retain(read_json(data),replay.parent,'original'):
            raise ValueError('An original completed replay failed exact binding')
    missing=sorted(set(range(spec['series_count']))-subject.keys())
    if missing!=order['missing_slots'] or known_failures-set(missing):
        raise ValueError('Recovery slots differ from the frozen original schedule')
    current=run/'remaining'; current.mkdir(); retry=[]
    for row in evaluate.run_rows(spec,missing,current):
        check()
        if not retain(row,current,'remaining'):
            if row['series_id'] in known_failures:
                raise RuntimeError('Previously retried transport slot failed twice')
            retry.append(row['series_id'])
    if retry:
        if len(retry)>order['maximum_new_transport_retries']:
            raise RuntimeError('More transport failures than the fixed safety ceiling')
        last=run/'ipc-retries'; last.mkdir()
        for row in evaluate.run_rows({**spec,'workers':1},sorted(retry),last):
            check()
            if not retain(row,last,'retry'):
                raise RuntimeError('Transport retry failed twice')
    ids=sorted(subject)
    if ids!=list(range(spec['series_count'])):
        raise ValueError('Recovery did not complete every original slot')
    manifest=run/'SOURCE_MANIFEST.json'; archive=run/'COMPLETE_SOURCE_REPLAYS.zip'
    atomic_json(manifest,{'at':utcnow(),'schedule':cfg['development_schedule'],'subjects':[subject[i] for i in ids],
                         'normal_complete':True,'official_game_seed_exposed':False})
    with ZipFile(archive,'x',compression=ZIP_STORED) as out:
        for i in ids:
            check(); episode=subject[i]['replay']; out.write(ROOT/episode,episode)
    atomic_json(run/'metrics.json',{'at':utcnow(),'protocol':params['protocol'],'complete':True,
        'source_BO3':len(subject),'source_archive':ref(archive),'source_manifest':ref(manifest),
        'official_source_journal':ref(journal),'paired_scores_read':0,'formal_BO3':0,
        'recovery_order':params['order'],'original_accepted':len(inventory['accepted']),
        'new_transport_failures':failures})
    progress(run,'sources_sealed',done=len(ids),target=len(ids),paired_scores_read=0)


def control():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='source_failed' or phase.get('source_recovery'):
            raise ValueError('Only the original immutable failed source has this recovery admission')
        cfg=read_json(verify(phase['protocol'])); spec=source_spec(read_json(verify(cfg['development_schedule'])))
        for item in cfg['source_runtime']:
            verify(item)
        original=ROOT/'runs'/phase['runs']['source']; folder=original/'source'
        original_attempt=read_json(verify(phase['source_attempt']))[0]
        committed={row['series_id']:row for row in map(json.loads,(folder/'series.jsonl').read_bytes().splitlines())}
        accepted=[]; errors=[]
        for path in sorted((folder/'results').glob('*.json')):
            row=read_json(path); i=row['series_id']; good=inspect_row(spec,row,folder)
            episode=folder/f'episode-{i:05d}.json.gz'
            if good:
                if committed.pop(i,None)!=row:
                    raise ValueError('Prior official journal and durable source disagree')
                accepted.append({'id':i,'row':ref(path),'replay':ref(episode)})
            else:
                errors.append({'id':i,'row':ref(path),'replay':ref(episode),'logs':ref(folder/f'agent-logs-{i:05d}.json')})
        if committed or [e['id'] for e in errors]!=[1340,1341] or len(accepted)!=1340 or original_attempt['status']!='failed':
            raise ValueError('Original receipts differ from diagnosed two-seat transport failure')
        missing=sorted(set(range(spec['series_count']))-{x['id'] for x in accepted})
        duration=ceil(1.3*original_attempt['counted_execution_seconds']*len(missing)/len(accepted))+1200
        policy_path=AUTONOMY/'policy.json'; policy=read_json(policy_path); cap=policy['budget']; used=state['budget_used']
        forecast=cfg['runtime']['source_workspace_forecast_bytes']; reserve=cfg['runtime']['physical_reserve_bytes']
        if shutil.disk_usage(ROOT).free<forecast+reserve or used['new_workspace_artifacts_gib']+forecast/2**30>cap['new_workspace_artifacts_gib_max']:
            raise ValueError('Recovery would exceed protected storage')
        old={k:cap[k] for k in ('cpu_job_wall_hours_max','executed_research_experiments_max')}
        preflight_seconds=8.7456691
        used['cpu_job_wall_hours']+=preflight_seconds/3600
        cap['cpu_job_wall_hours_max']=max(old['cpu_job_wall_hours_max'],ceil((used['cpu_job_wall_hours']+
            cap['cpu_job_wall_hours_reserved_final']+(duration+2100+cfg['runtime']['pair_ceiling_seconds'])/3600+.25)*100)/100)
        cap['executed_research_experiments_max']=max(old['executed_research_experiments_max'],
            used['executed_research_experiments']+2+policy['stopping']['new_raw_research_runs_reserved_final'])
        inventory=STUDY/'SOURCE_RECOVERY_INVENTORY.json'
        order=STUDY/'SOURCE_RECOVERY_ORDER.json'
        atomic_json(inventory,{'at':utcnow(),'original_attempt':phase['source_attempt'],
            'original_stdout':ref(original/'worker-stdout.log'),'original_stderr':ref(original/'worker-stderr.log'),
            'original_journal':ref(folder/'series.jsonl'),'accepted':accepted,'transport_failures':errors,
            'diagnosis':'Both seats of the same opponent stopped at the isolated transport boundary. EOF and broken pipe prove the transport closed, without establishing why the child exited.'})
        atomic_json(order,{'at':utcnow(),'protocol':phase['protocol'],'original_inventory':ref(inventory),
            'fixed_schedule':cfg['development_schedule'],'workers':2,'missing_slots':missing,'original_transport_slots':[1340,1341],
            'maximum_new_transport_retries':8,'hard_seconds':duration,'physical_reserve_bytes':reserve,
            'budget_before':old,'budget_after':{k:cap[k] for k in old},'original_charges_preserved':True,
            'earlier_unregistered_preflight_seconds':preflight_seconds,
            'budget_rule':'Measured remaining source cost plus 30 percent and 1200 seconds for assembly. Final reserves remain protected.',
            'runtime':[ref(Path(__file__)),ref(ROOT/'ptcg_lab/isolated_policy.py'),*cfg['source_runtime']],
            'paired_scores_opened':0})
        atomic_json(policy_path,policy)
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs4-attackcontinuity-source-recovery_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); deadline=time.time()+duration
        params=run/'PARAMETERS.json'
        atomic_json(params,{'protocol':phase['protocol'],'order':ref(order),'deadline':deadline})
        identity={'run_id':rid,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),
                  'job_kind':'HS4_attackcontinuity_source_recovery','compute_kind':'cpu','limit_seconds':duration}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'params':ref(params),'deadline_unix':deadline})
        phase.update(status='source_recovery_active',source_recovery=ref(order))
        phase['runs']['source_recovery']=rid
        used['executed_research_experiments']+=1
        state['research_stage']['regular_raw_runs']+=1
        state.update(active_job=identity,active_run_id=rid,current_phase='HS4_ATTACKCONTINUITY_SOURCE_RECOVERY_ACTIVE',
                     next_action='Observe the exact recovery lease, original intact complete sources and unchanged schedule')
        save(state); print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob(); error=None; pid=None
        try:
            with (run/'worker-stdout.log').open('wb') as stdout,(run/'worker-stderr.log').open('wb') as stderr:
                child=subprocess.Popen([sys.executable,str(Path(__file__)),'worker',str(params)],cwd=ROOT,stdout=stdout,stderr=stderr)
                pid=child.pid
                try:
                    guard.assign(pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                try:
                    if child.wait(timeout=max(1,deadline-time.time())):
                        error=f'Source recovery worker exited {child.returncode}'
                except subprocess.TimeoutExpired:
                    guard.close(); child.wait(timeout=30); error='Recovery reached its immutable hard time limit'
        except Exception as exc:
            error=str(exc)
        finally:
            guard.close()
        attempts=run/'attempts.json'; elapsed=time.monotonic()-began
        atomic_json(attempts,[{'attempt':1,'status':'failed' if error else 'complete','worker_pid':pid,
                              'counted_execution_seconds':elapsed,'GPU_seconds':0,'error':error}])
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('Original tracked recovery lease was replaced')
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in run.rglob('*') if f.is_file())/2**30
        phase['source_recovery_attempt']=ref(attempts)
        if error:
            phase.update(status='source_recovery_failed',failure=error)
        else:
            metrics=run/'metrics.json'; result=read_json(metrics)
            if (not result['complete'] or result['source_BO3']!=cfg['cohorts']['initial_development_BO3']
                    or result['protocol']!=phase['protocol'] or result['recovery_order']!=phase['source_recovery']):
                raise ValueError('Source recovery metrics do not prove complete original coverage')
            phase.update(status='source_archived',source_metrics=ref(metrics),
                         source_cost_seconds=original_attempt['counted_execution_seconds']+elapsed)
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(state,phase['status'].upper(),'Census the complete original schedule' if not error else 'Inspect exact retained source evidence',
                began,[inventory,order])
        JOB_LOCK.unlink()
        if error:
            raise RuntimeError(error)
        print(json.dumps({'run':rid,'metrics':phase['source_metrics']}),flush=True)


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='worker':
        recover(Path(sys.argv[2]).resolve())
    else:
        control()
