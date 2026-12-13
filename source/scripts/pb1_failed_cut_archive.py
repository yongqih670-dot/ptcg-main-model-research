"""Bounded original-case CPU terminal archive; never retries GPU learning."""
from pathlib import Path
import argparse
import base64
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import time
import psutil
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob

RUN='20261109T213406Z_pb1-joint-supervised-004_d29451'


def child(support,limit):
    import torch
    torch.set_num_threads(1)
    from ptcg_lab.pb1_ssh_stream import open_readonly_stream
    from ptcg_lab.archive_outbox import drain_available
    from ptcg_lab.archive_compressed import verify_archive
    from ptcg_lab.archive_ack import validate_ack
    from ptcg_lab.framework_v2_training import semantic_digest
    run=ROOT/'runs'/RUN
    config=read_json(run/'config.json')
    lease=read_json(run/'remote-job.json')
    source=run/'source/ptcg_lab'
    manifest=read_json(run/'remote-training-manifest.json')
    encoded=base64.b64decode(manifest['framework_v3_manifest_base64'],validate=True)
    import hashlib
    if hashlib.sha256(encoded).hexdigest()!=manifest['framework_v3_manifest_sha256']:raise ValueError('Original source binding differs')
    deadline=time.time()+limit-15
    stream=open_readonly_stream(config,source,support,deadline)
    try:
        result=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
            'source_checker_hashes':json.loads(encoded)['runtime_sources'],'deadline_unix':deadline})
        if not result['attached_terminal_only'] or result['identity']!=lease['identity']:raise ValueError('Original terminal identity differs')
        atomic_json(support/'owned-terminal-attachment.json',result)
        for name in ['recovery-v2.json','framework-v2-cadence.jsonl','latest-exact-GPU-restore.json',
            'PB1-frozen-start-index.json','BC-validation-before.json','BC-validation-after.json',
            'PB1-real-full-BPTT.json','PB1-BC-next-step-reference.json','PB1-BC-cold-next-step-comparison.json',
            'PB1-BC-next-step-timing.json','payload-config.json','derived-inheritance.json','training-updates.json',
            'league.json','progress.json','failure.json','metrics.json']:
            data=[];offset=0
            while True:
                row=stream.request('read_file',{'path':name,'offset':offset,'count':256*1024,'optional':True})
                if row.get('exists') is False:break
                if row['size']>8*2**20:raise ValueError('Bounded original metadata only')
                block=base64.b64decode(row['base64'],validate=True)
                if hashlib.sha256(block).hexdigest()!=row['sha256']:raise ValueError('Metadata chunk differs')
                data.append(block);offset+=len(block)
                if offset==row['size']:
                    path=run/'remote-results'/('training-metrics.json' if name=='metrics.json' else name)
                    raw=b''.join(data)
                    if path.exists():
                        if path.read_bytes()!=raw:raise ValueError('Never overwrite a prior result')
                    else:path.write_bytes(raw)
                    break
                if not block:raise EOFError('Metadata stalled')
        existing={}
        archive=run/'online-archive'
        for path in (archive/RUN/'acks').glob('*.json'):
            ack=read_json(path);verify_archive(archive,ack)
            existing[ack['sha256']]={'archive_root':archive,'ack':ack}
        def progress(row,done):
            if time.time()>deadline-20:raise TimeoutError('Original finite terminal support closing reserve')
            atomic_json(support/'progress.json',{'at':utcnow(),'object':row['object'],'bytes_done':done,'bytes_total':row['bytes']})
        while True:
            if time.time()>deadline-20:raise TimeoutError('Original terminal archive bound')
            drained=drain_available(stream,archive,RUN,140,existing,progress=progress,storage_codec='gzip')
            if drained['pending_objects']==0:break
        stream.request('close')
    finally:stream.close()
    acks=[read_json(p) for p in (archive/RUN/'acks').glob('*.json')]
    by_object={}
    for ack in acks:
        validate_ack(ack,RUN,140,ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
        verify_archive(archive,ack)
        by_object[ack['object']]=ack
    def load(ref):
        ack=by_object[ref['path']]
        if (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Graph object ACK differs')
        return torch.load(io.BytesIO(verify_archive(archive,ack,collect=True)),map_location='cpu',weights_only=False)
    index=read_json(run/'remote-results/recovery-v2.json')
    points=[]
    for point in index['points']:
        value={**load(point['model']['object']),**load(point['tail'])}
        value.pop('v2_reference_map')
        expected=value.pop('state_semantic_sha256')
        observed=semantic_digest(value)
        counts=sorted({float(row['step']) for row in value['optimizer']['state'].values()})
        matches=[]
        for step in (0,1,2,3,4):
            trial=copy.deepcopy(value)
            for row in trial['optimizer']['state'].values():row['step'].fill_(step)
            if semantic_digest(trial)==expected:matches.append(step)
        points.append({'generation':point['generation'],'model_revision':value['model_state_revision'],
            'stored_Adam_step_values':counts,'expected_full_state_semantic_sha256':expected,
            'observed_full_state_semantic_sha256':observed,'full_state_hash_matches':observed==expected,
            'matching_Adam_counter_only_counterfactuals':matches,
            'positive_supervised_steps':value['supervised_state']['positive_optimizer_steps'],
            'nonforced_exposures':value['supervised_state']['nonforced_exposures']})
    atomic_json(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json',{'at':utcnow(),'complete':True,
        'original_failed_run':RUN,'original_failure_not_reclassified':True,
        'source_points':points,'full_original_hash_ACK_count':len(acks),'all_queued_bytes_local_and_server_retained':True,
        'read_only_state_diagnosis_no_optimizer_calls':True,'actual_GPU_cold_acceptance_passed':False,
        'new_GPU_or_scientific_updates':0,'counterfactuals_are_diagnosis_only_not_accepted_repaired_states':True})
    atomic_json(support/'verified-archive-catalog.json',{'source_run_id':RUN,
        'objects':[{'storage':'gzip_ack','sha256':ack['sha256'],'archive_root':archive.relative_to(ROOT).as_posix(),'ack':ack} for ack in acks],
        'all_full_raw_and_encoded_SHA256_verified':True,'acceptance_claimed':False})
    print(json.dumps({'complete':True,'archive_ACKs':len(acks),'actual_points':points}),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--child',action='store_true')
    parser.add_argument('--limit',type=float)
    args=parser.parse_args()
    run=ROOT/'runs'/RUN
    support=run/'CPU-terminal-failure-support-001'
    if args.child:
        child(support,args.limit)
        return
    started=time.monotonic()
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Sole original controller must be idle')
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote
    validate_no_unreconciled_remote(ROOT,{'remote_job':read_json(run/'remote-job.json')})
    spent=sum(row['counted_execution_seconds'] for row in read_json(run/'attempts.json'))+read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    probe=read_json(run/'LIVE_OWNED_READONLY_001.json')['CPU_seconds']
    local_support=60 # Conservative bound for local repair/driver preparation and tests.
    limit=min(1000,1800-spent-probe-local_support-20)
    phase=state['forward_phases']['PB1']
    remaining=(phase['CPU_hours_max']-(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours']))*3600
    if limit<60 or limit+probe+local_support>remaining:raise ValueError('Original1800s and PB1 CPU limits must fit')
    if shutil.disk_usage(ROOT).free<20*2**30+512*2**20:raise OSError('Original physical free reserve')
    support.mkdir(exist_ok=False)
    lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x') as out:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RUN,'scope':'original failed PB1 raw finite CPU terminal support'},out)
    state.update(active_run_id=RUN,active_job={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RUN,
        'compute_kind':'cpu','job_kind':'PB1_failed_raw_CPU_archive','limit_seconds':limit})
    atomic_json(state_path,state)
    (support/'controller-source.py').write_bytes(Path(__file__).read_bytes())
    atomic_json(support/'experiment.json',{'at':utcnow(),'same_original_raw':RUN,'one_finite_support_attempt':True,
        'prior_original_GPU_and_preparation_seconds':spent,'prior_probe_seconds':probe,'local_support_upper_bound_seconds':local_support,
        'maximum_support_seconds':limit,'combined_original_case_ceiling_seconds':1800,'GPU_calls_or_service_start_permitted':False})
    code=None
    try:
        job=KillOnCloseJob()
        try:
            with (support/'stdout.log').open('wb') as out,(support/'stderr.log').open('wb') as err:
                process=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-B',str(Path(__file__).resolve()),'--child','--limit',str(limit)],
                    cwd=ROOT,stdout=out,stderr=err,env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
                job.assign(process.pid)
                atomic_json(support/'process.json',{'pid':process.pid,'created':psutil.Process(process.pid).create_time()})
                try:code=process.wait(timeout=max(1,limit-(time.monotonic()-started)))
                except subprocess.TimeoutExpired:pass
        finally:
            job.close()
            if process.poll() is None:process.kill()
            process.wait(timeout=10)
    finally:
        elapsed=time.monotonic()-started
        charged=elapsed+probe+local_support
        receipt=support/'attempt.json'
        atomic_json(receipt,{'at':utcnow(),'attempt':1,'result':'complete' if code==0 else 'failed','exit_code':code,
            'CPU_seconds':charged,'support_elapsed_seconds':elapsed,'prior_separate_probe_seconds':probe,
            'local_preparation_conservative_upper_bound_seconds':local_support,'GPU_seconds':0,
            'original_attempt_and_fees_unchanged':True,'no_new_engineering_or_research_raw':True})
        state=read_json(state_path)
        state['budget_used']['cpu_job_wall_hours']+=charged/3600
        phase=state['forward_phases']['PB1']
        for upper,lower in [('CPU','cpu'),('GPU','gpu')]:phase[upper+'_seconds_charged']=(state['budget_used'][lower+'_job_wall_hours']-phase['baseline_budget_used'][lower+'_job_wall_hours'])*3600
        ref={'path':receipt.relative_to(ROOT).as_posix(),'sha256':sha256(receipt),'CPU_seconds':charged}
        phase.setdefault('support_CPU_receipts',[]).append(ref)
        phase['latest_failure_terminal_support']=ref
        state.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action='PB1 original failed cut finite CPU archive support')
        atomic_json(state_path,state)
        latest_path=ROOT/'research/autonomy/latest-continuation.json'
        latest=read_json(latest_path)
        latest.update(at=utcnow(),active_run_id=None,active_job_identity=None,PB1=phase,budget_snapshot=state['budget_used'],
            next_action='All8engineering raws consumed; seal actual failure and causal CPU repair. No new GPU/engineering/science until required forward permission and real gates. Earlier raw9-only proposal is obsolete after case8 failure.')
        atomic_json(latest_path,latest)
        if lock.exists() and read_json(lock)['pid']==os.getpid():lock.unlink()
        print({'result':'complete' if code==0 else 'failed','CPU_seconds':charged,'original_raw':RUN,'new_raw':False},flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
