"""One bounded, identity-fenced stop after confirmed local mandatory-path defect."""
import hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from round_scope import read,save,sha
from fenced_terminal_support import finish_failed_exchange

def main():
    start=time.monotonic();job=ROOT/'reports/job-framework-v23-20261109T032620Z-789fae3ffc'
    diagnosis=read(ROOT/'reports/READONLY_CONTROLLER_IMPORT_DIAGNOSIS.json')
    assert diagnosis['returncode']==0 and not json.loads(diagnosis['stdout'])['module_present']
    marker={'status':'INVALID_STOP_LATER_GPU_CONFIRMED_LOCAL_DEPENDENCY_DEFECT','first_error':'Actual script-launch controller path cannot resolve ptcg_lab required by bounded_cpu_client.verify_original; CPU tests injected PROJECT and masked this production-entry context.','diagnosis_sha256':sha(ROOT/'reports/READONLY_CONTROLLER_IMPORT_DIAGNOSIS.json'),'case':'framework-v23-20261109T032620Z-789fae3ffc','stop_is_preemptive_before_known_archive_failure':True,'GPU_math_failure_not_asserted':True,'do_not_modify_frozen_sources_or_continue_round':True,'no_GPU_retry_fifth_case_or_replacement':True,'observed_unix':time.time()}
    save(ROOT/'reports/STOP_LOSS.json',marker)
    proof=finish_failed_exchange(read(job/'REQUEST.json'),job)
    save(ROOT/'reports/BOUNDED_OWNED_STOP_COMPLETE.json',proof)
    save(ROOT/'reports/preparation-owned-stop.json',{'aggregation_id':'framework-v23-owned-stop-control','kind':'CPU','charged_seconds':time.monotonic()-start,'maximum_seconds':30,'attempt':1,'science_credit':0,'only_exact_owned_unit_stopped':True})
    print(json.dumps({'status':'OWNED_UNIT_STOPPED_AND_EMPTY_CGROUP_VERIFIED','case':proof['case'],'after':proof['after'],'CPU_seconds':time.monotonic()-start}))
if __name__=='__main__':main()
