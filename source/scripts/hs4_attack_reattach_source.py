"""Resume the completed attack source archive by original bytes after a slow link."""
from datetime import datetime
from math import ceil
import os
from pathlib import Path
import sys
import time

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

from pb2_hdd4_artifact_job import collect
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from scripts.hs4_attack_history import ATTACK,publish
from scripts.hs4_register import AUTONOMY,OWNER,ref,verify
from scripts.hs4_value_control import JOB_LOCK,LOCK


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); phase=state['forward_phases']['HS4']['attack']
        if state['controller_thread_id']!=OWNER or phase['status']!='source_active':
            raise ValueError('There is no incomplete return for this sole controller')
        run=ROOT/'runs'/phase['runs']['source']; original=read_json(JOB_LOCK)
        reg=read_json(run/'REGISTRATION.json'); cap=read_json(run/'SOURCE_INPUTS.json'); params=cap['parameters']
        error=read_json(run/'CONTROL_ERROR.json'); handle=read_json(run/'remote-job.json')
        remote=read_json(run/'remote-terminal.json'); prop=remote['properties']
        target=read_json(run/'ARTIFACT_SOURCE_IDENTITY.json'); progress=read_json(run/'TRANSFER_PROGRESS.json')
        archive=run/'artifacts.zip'; have=archive.stat().st_size
        if (phase.get('source_return_recovery') or state['active_job']!=original or original!=reg['identity']
                or state['active_run_id']!=run.name or phase['protocol']!=reg['protocol']
                or params['response_protocol']!=phase['protocol']
                or sha256(run/'frozen-inputs.zip')!=cap['zip_sha256']
                or params['deadline_unix']!=reg['deadline_unix'] or not remote['terminal']
                or prop['InvocationID']!=handle['invocation_id'] or prop['ExecMainStartTimestampMonotonic']!=handle['start_monotonic']
                or prop['Result']!='success' or prop['ExecMainStatus']!='0'
                or not remote.get('metrics',{}).get('complete') or remote['metrics']['source_BO3']!=1024
                or not any(fragment in error['error'] for fragment in ('Bounded return window ended','Return timed out'))
                or progress['target_bytes']!=target['bytes'] or not 0<have<=target['bytes']
                or (run/'metrics.json').exists() or (run/'ARTIFACT_DOWNLOAD.json').exists()):
            raise ValueError('Only the authenticated original successful but incompletely downloaded source can resume')
        try:
            owner=psutil.Process(original['pid'])
            if owner.create_time()==original['created'] and owner.is_running():
                raise ValueError('Original collector is still active')
        except psutil.NoSuchProcess:
            pass
        rate=have/max(1,progress['elapsed_seconds'])
        avail=int(params['deadline_unix']-time.time())-120
        seconds=min(avail,max(180,ceil(1.6*(target['bytes']-have)/rate+180)))
        if seconds<=35:
            raise TimeoutError('Original absolute ticket does not have sufficient protected return time')
        evidence=run/'archive-reattach'; evidence.mkdir()
        first=(datetime.fromisoformat(error['at'])-datetime.fromisoformat(reg['at'])).total_seconds()
        first_receipt=evidence/'ORIGINAL_RETURN_BOUNDARY.json'
        atomic_json(first_receipt,{'at':utcnow(),'original_scope':reg['protocol'],'original_job':original,
            'original_local_reported_elapsed_seconds':first,'first_return_error':ref(run/'CONTROL_ERROR.json'),
            'server_success':ref(run/'remote-terminal.json'),'archive_identity':ref(run/'ARTIFACT_SOURCE_IDENTITY.json'),
            'partial_exact_bytes':have,'byte_prefix_SHA256':sha256(archive),'measured_bytes_per_second':rate,
            'remaining_original_return_seconds':seconds,'original_deadline_unix':params['deadline_unix'],
            'remote_compute_restarted':False})
        local={**original,'pid':os.getpid(),'created':psutil.Process().create_time()}
        phase['source_return_recovery']=ref(first_receipt); state['active_job']=local
        atomic_json(JOB_LOCK,local)
        publish(state,'SOURCE_RETURN_RECOVERY','Collect immutable original source bytes under the same absolute deadline',began,[])
        begin_collect=time.monotonic()
        metrics=collect(ROOT,run,read_json(ROOT/'configs/ac1-native-ppo-003.json'),{**params,'download_seconds_max':seconds},
                        handle,[reg['output']],audit=evidence)
        follow=time.monotonic()-begin_collect
        if metrics!=remote['metrics'] or sha256(archive)!=target['sha256'] or read_json(JOB_LOCK)!=local:
            raise ValueError('Resumed source package differed from its original terminal identity')
        attempts=run/'attempts.json'
        atomic_json(attempts,[{'attempt':1,'result':'completed_compute_interrupted_return_then_sealed',
            'counted_execution_seconds':first+follow,'GPU_seconds':0,'source_BO3':1024,
            'original_transport_seconds_charged':first,'continuation_return_seconds_charged':follow,
            'recovery':phase['source_return_recovery']}])
        used=state['budget_used']
        used['cpu_job_wall_hours']+=(first+follow)/3600
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for folder in (run,ROOT/reg['output']) for f in folder.rglob('*')
                                              if f.is_file())/2**30
        phase.update(status='source_archived',source_metrics=ref(run/'metrics.json'),source_attempt=ref(attempts))
        state.update(active_job=None,active_run_id=None,last_run_id=run.name)
        publish(state,'SOURCE_ARCHIVED','Admit the independently frozen attack pairs after full source verification',time.monotonic(),[])
        JOB_LOCK.unlink()
        print({'run':run.name,'source_BO3':1024,'original_bytes':target['bytes'],'resumed_bytes':target['bytes']-have},flush=True)


if __name__=='__main__':
    main()
