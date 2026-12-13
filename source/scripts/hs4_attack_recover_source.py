"""Account an authenticated zero-work storage rejection and retry the fixed schedule."""
from datetime import datetime
import json
from math import ceil
from pathlib import Path
import sys
import time

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.storage_profile import ACTIVE
from scripts.hs4_attack_history import ATTACK,publish
from scripts.hs4_register import AUTONOMY,OWNER,ref,verify
from scripts.hs4_value_control import LOCK,JOB_LOCK


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); phase=state['forward_phases']['HS4']['attack']
        ident=read_json(JOB_LOCK); run=ROOT/'runs'/phase['runs']['source']
        reg=read_json(run/'REGISTRATION.json'); probe=read_json(run/'CAPACITY_OBSERVATION.json')
        failed=read_json(run/'CONTROL_ERROR.json'); params=read_json(run/'SOURCE_INPUTS.json')['parameters']
        profile=params['hs1_storage_profile']; configured=profile['hard_max_bytes']
        used=probe['workspace_bytes']; growth=params['total_staging_growth_bytes']; free=probe['filesystem_free']
        if (state['controller_thread_id']!=OWNER or state['active_run_id']!=run.name or state['active_job']!=ident
                or ident!=reg['identity'] or phase['status']!='source_active' or phase.get('source_retry_receipt')
                or reg['protocol']!=phase['protocol'] or reg['authority']!=phase['authority']
                or probe['exact_owned_job_exists'] or probe['active_project_service_lines'] or not probe['base_profile_verified']
                or configured!=probe['configured_hard_ceiling'] or growth!=probe['requested_growth']
                or free-growth<profile['free_reserve_bytes'] or used+growth<=configured
                or any((run/name).exists() for name in ('PREUPLOAD_CAPACITY_ADMISSION.json','INPUT_TRANSFER.json','remote-job.json','metrics.json'))
                or (ROOT/reg['output']).exists() or 'Original bounded RPC failed' not in failed['error']):
            raise ValueError('Source retry only supports the specific authenticated pretransfer logical-capacity failure')
        try:
            old=psutil.Process(ident['pid'])
            if old.create_time()==ident['created'] and old.is_running():
                raise ValueError('The registered process is still live')
        except psutil.NoSuchProcess:
            pass
        attempt=run/'attempts.json'
        elapsed=(datetime.fromisoformat(failed['at'])-datetime.fromisoformat(reg['at'])).total_seconds()
        atomic_json(attempt,[{'attempt':1,'result':'rejected_logical_capacity_before_staging','charged_CPU_seconds':elapsed,
            'GPU_seconds':0,'source_BO3':0,'remote_service_created':False,'read_only_proof':ref(run/'CAPACITY_OBSERVATION.json')}])
        receipt=ATTACK/'SOURCE_CAPACITY_RECOVERY.json'; target=ATTACK/'PREREGISTRATION_STORAGE_AMENDMENT.json'
        old_protocol=phase['protocol']; doc=read_json(verify(old_protocol))
        boundary=ATTACK/'SERVER_STORAGE_AMENDMENT.json'
        required=used+growth+384*2**20
        atomic_json(boundary,{'at':utcnow(),'authority':phase['authority'],'project_root':ACTIVE,
            'capacity_proof':ref(run/'CAPACITY_OBSERVATION.json'),'base_profile_SHA256':profile['base_profile_canonical_sha256'],
            'old_server_ceiling_bytes':configured,'new_server_ceiling_bytes':ceil(required/2**30)*2**30,
            'physical_free_reserve_bytes':profile['free_reserve_bytes'],'cases':['HS4_attack_source','HS4_attack_holdout'],
            'basis':'Observed retained workspace bytes plus the same 3 GiB source staging bound and the anticipated 384 MiB paired scoring bound, rounded up to whole GiB. Existing base profile and all ownership/physical safeguards remain intact.'})
        binding=ref(ROOT/'scripts/hs4_value_control.py')
        doc['runtime_bindings']=[binding if x['path']==binding['path'] else x for x in doc['runtime_bindings']]
        atomic_json(target,{**doc,'original_protocol':old_protocol,'storage_amendment':ref(boundary),
            'scientific_inputs_changes':0})
        policy_path=AUTONOMY/'policy.json'; policy=read_json(policy_path); num=policy['budget']['executed_research_experiments_max']
        policy['budget']['executed_research_experiments_max']=num+1
        atomic_json(receipt,{'at':utcnow(),'original_protocol':old_protocol,'resumed_protocol':ref(target),
            'original_failed_run':run.name,'original_attempt':ref(attempt),'original_remote_service_never_existed':True,
            'server_boundary':ref(boundary),'retained_protected_raws':policy['stopping']['new_raw_research_runs_reserved_final'],
            'project_raw_before':num,'project_raw_after':num+1,'same_preregistered_schedule':doc['fresh_schedule']})
        atomic_json(policy_path,policy)
        used_budget=state['budget_used']
        used_budget['cpu_job_wall_hours']+=(elapsed+probe['read_only_support_seconds'])/3600
        used_budget['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in run.rglob('*') if p.is_file())/2**30
        phase.update(status='source_admitted',protocol=ref(target),source_retry_receipt=ref(receipt),
                     failed_runs={'source':[run.name]},server_storage_boundary=ref(boundary))
        del phase['runs']['source']
        state.update(active_run_id=None,active_job=None,last_run_id=run.name)
        publish(state,'SOURCE_CAPACITY_RECONCILED','Retry the exact unchanged source schedule under the authenticated attack-only capacity allowance',
                began,[boundary,target,receipt])
        if read_json(JOB_LOCK)!=ident:
            raise ValueError('Source lock identity changed before safe finite recovery')
        JOB_LOCK.unlink()
        print(json.dumps(read_json(receipt)),flush=True)


if __name__=='__main__':
    main()
