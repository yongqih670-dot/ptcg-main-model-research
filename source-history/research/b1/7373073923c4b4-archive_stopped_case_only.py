"""Only seal the failed case; explicit local import bootstrap, never a benchmark."""
import json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
# This fixes only this separate failed-evidence reader's dependency context.
# The stopped controller and its frozen measured sources remain untouched.
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(ROOT))
from round_scope import read,save,sha,protocol_check
from accounting import available
from serial_case_archive import CaseArchive

def main():
    job=ROOT/'reports/job-framework-v23-20261109T032620Z-789fae3ffc';directory=ROOT/'reports/case-0'
    assert (ROOT/'reports/STOP_LOSS.json').exists()
    assert not (directory/'CASE_REQUIRED_COMPLETE.json').exists()
    assert not (directory/'CASE_ACCEPTED.json').exists()
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    proof=read(ROOT/'reports/BOUNDED_OWNED_STOP_COMPLETE.json')
    assert proof['terminal_proven'] and proof['empty_owned_cgroup']
    assert available()['CPU']>=2220
    protocol_check()
    save(directory/'FAILED_CASE_ARCHIVE_ONLY.json',{'status':'CPU_ORIGINAL_RETENTION_ONLY_NOT_VALID_PERFORMANCE','case':proof['case'],'controlled_GPU_stop_remains_failed':True,'no_case_timer_restart_or_repair':True,'no_GPU_or_science_or_new_acceptance':True,'local_bootstrap_PROJECT_explicitly_added_only_for_failure_sealing':True,'frozen_protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'case_archive_total_max_seconds':2100,'session_job_max_seconds':1800,'request_max_seconds':600})
    raw=read(job/'stdout.json');start=time.monotonic();catalog=CaseArchive(0,job,raw).run()
    save(directory/'FAILED_CASE_ORIGINALS_SEALED.json',{'status':'PASS_ORIGINAL_RETENTION_ONLY_CASE_REMAINS_INVALID','source_files':len(catalog['files']),'source_raw_bytes':sum(r['bytes'] for r in catalog['files']),'catalog_sha256':sha(directory/'COMPLETE_ORIGINAL_CATALOG.json'),'original_proofs_sha256':sha(directory/'VERIFIED_ORIGINALS.json'),'actual_CPU_archive_seconds':time.monotonic()-start,'no_GPU_restarted':True,'no_case_accepted':True})
    print(json.dumps({'status':'FAILED_CASE_FULL_ORIGINALS_SEALED','files':len(catalog['files']),'bytes':sum(r['bytes'] for r in catalog['files'])}))
if __name__=='__main__':main()
