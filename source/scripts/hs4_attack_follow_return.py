"""Return the original route archive via the existing resumable SFTP path."""
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import time

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

from pb2_hdd4_artifact_job import collect
from pb2_remote_transport import bounded_rpc,download_archive_sftp,render
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from scripts.hs4_attack_follow_control import publish
from scripts.hs4_register import AUTONOMY,OWNER,ref
from scripts.hs4_value_control import JOB_LOCK,LOCK


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        s=read_json(AUTONOMY/'state.json'); p=s['forward_phases']['HS4']['attackfollow']
        run=ROOT/'runs'/p['runs']['development']; saved=read_json(JOB_LOCK); reg=read_json(run/'REGISTRATION.json')
        if (s['controller_thread_id']!=OWNER or p['status']!='linux_active' or p.get('transport_resume')
                or s['active_run_id']!=run.name or s['active_job']!=saved or reg['identity']!=saved):
            raise ValueError('There is no eligible exact original route return')
        try:
            owner=psutil.Process(saved['pid'])
            if owner.create_time()==saved['created'] and owner.is_running():
                raise ValueError('Original controller is still active')
        except psutil.NoSuchProcess:
            pass
        failure=read_json(run/'CONTROL_ERROR.json'); terminal=read_json(run/'remote-terminal.json')
        params=read_json(run/'SOURCE_INPUTS.json')['parameters']; handle=read_json(run/'remote-job.json')
        remote=terminal['properties']; metrics=terminal['metrics']; deadline=params['deadline_unix']
        expected=read_json(run/'ARTIFACT_SOURCE_IDENTITY.json'); archive=run/'artifacts.zip'; n=archive.stat().st_size
        if (not terminal['terminal'] or remote['InvocationID']!=handle['invocation_id'] or
                remote['ExecMainStartTimestampMonotonic']!=handle['start_monotonic'] or remote['Result']!='success' or
                remote['ExecMainStatus']!='0' or metrics['source_count']!=68 or metrics['original_diagonal_parity']!={'complete':544}
                or params['response_protocol']!=p['protocol'] or any((run/k).exists() for k in ('metrics.json','ARTIFACT_DOWNLOAD.json'))
                or not 0<n<=expected['bytes'] or not any(m in failure['error'] for m in ('return window','Return timed out'))):
            raise ValueError('Route code did not fail strictly in transport after a complete original result')
        proof=run/'return-reattach'; proof.mkdir(); prefix=sha256(archive)
        config=read_json(ROOT/'configs/ac1-native-ppo-003.json'); src=params['job']+'/artifacts.zip'
        same=bounded_rpc(config,render('''import hashlib,json,os,pathlib
p=pathlib.Path(SRC); assert p.resolve()==p and p.is_relative_to(pathlib.Path(OWNED)/'jobs') and p.stat().st_uid==os.getuid()==1005
with p.open('rb') as f:
 data=f.read(N); prefix=hashlib.sha256(data).hexdigest()
with p.open('rb') as f: full=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'prefix_sha256':prefix,'sha256':full,'bytes':p.stat().st_size}))
''',SRC=src,OWNED=params['project_root'],N=n),proof,deadline,60,True)
        if same!={**expected,'prefix_sha256':prefix}:
            raise ValueError('Original remote route archive does not match the received prefix')
        first=(datetime.fromisoformat(failure['at'])-datetime.fromisoformat(reg['at'])).total_seconds()
        boundary=proof/'ORIGINAL_TRANSPORT_BOUNDARY.json'
        atomic_json(boundary,{'at':utcnow(),'original_attempt':saved,'terminal':ref(run/'remote-terminal.json'),
            'original_error':ref(run/'CONTROL_ERROR.json'),'verified_prefix':same,'prefix_bytes':n,'original_elapsed_seconds':first,
            'original_deadline_unix':deadline,'unchanged_source_BO3':68,'new_remote_compute':False})
        local={**saved,'pid':os.getpid(),'created':psutil.Process().create_time()}
        s['active_job']=local; atomic_json(JOB_LOCK,local); p['transport_resume']=ref(boundary)
        publish(s,'RETURN_RESUME','Resume and SHA-verify the original Linux route archive by SFTP',start,[])
        available=int(deadline-time.time())-180
        if available<=60:
            raise TimeoutError('Original absolute return ticket is nearly exhausted')
        resumed_start=time.monotonic()
        download_archive_sftp(config,ROOT,proof,src,archive,expected,deadline,available)
        collection=proof/'merge'; collection.mkdir()
        output=collect(ROOT,run,config,{**params,'download_seconds_max':120},handle,[reg['output']],audit=collection)
        if output!=metrics or sha256(archive)!=expected['sha256'] or read_json(JOB_LOCK)!=local:
            raise ValueError('Returned original route archive identity changed')
        attempt=run/'attempts.json'; added=time.monotonic()-resumed_start
        atomic_json(attempt,[{'attempt':1,'result':'completed_compute_return_resumed','counted_execution_seconds':first+added,
            'original_transport_elapsed_seconds':first,'recovery_transport_elapsed_seconds':added,'GPU_seconds':0,
            'return_boundary':ref(boundary),'SFTP':ref(proof/'RESUMED_TRANSFER.json')}])
        s['budget_used']['cpu_job_wall_hours']+=first/3600
        s['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for d in (run,ROOT/reg['output']) for f in d.rglob('*') if f.is_file())/2**30
        p.update(status='routes_archived',routes=ref(run/'metrics.json'),development_attempt=ref(attempt))
        s.update(active_job=None,active_run_id=None,last_run_id=run.name)
        publish(s,'ROUTES_ARCHIVED','Open the original same-platform route analysis',resumed_start,[])
        JOB_LOCK.unlink()
        print(json.dumps({'run':run.name,'source_count':68,'verified_original_full_bytes':expected['bytes'],'progress':p['routes']}),flush=True)


if __name__=='__main__':
    main()
