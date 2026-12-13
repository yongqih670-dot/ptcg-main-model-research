"""Engineering-only current pointer; no science state or Goal is changed."""
from common import *
def main():
    latest=R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json'
    backup=R/'reports/PREVIOUS_LATEST_FRAMEWORK_CONTINUATION.json'
    if not backup.exists():backup.write_bytes(latest.read_bytes())
    spec=read(R/'reports/NEW_SOURCE.json');attempt=read(R/'reports/GPU-ATTEMPT.json')
    value={'status':'ONE_BOUNDED_GPU_MONITOR_AND_ARCHIVE_ACCEPTANCE_ACTIVE','revision':str(R),'scope_sha256':sha(R/'SCOPE.json'),
      'case':spec['case'],'manifest_sha256':spec['manifest_sha256'],'unit':'ptcg-monitor-v18-'+spec['case'][-10:]+'-gpu.service',
      'tracked_foreground_exec_session':79370,'CPU_seconds_paid_so_far':paid()['CPU'],'GPU_fee_pending_whole_terminal_receipt':True,
      'old_originals_complete':True,'old_files':37,'old_raw_bytes':44964875,
      'CPU39Linux_checks_and_300_inventory_admission_passed':True,'GPU_attempts':1,'GPU_whole_seconds_max':1200,'CPU_phase_seconds_max':3000,
      'no_auto_GPU_retry_B4_or_science':True,'post_GPU':'Only same original terminal-source bounded read-only archive, independent hashes/census/XML/clock/coverage, fee seal. If real failure stop, no new acceptance.',
      'original_science_policy_state_and_Goal_unchanged':True,'scope_direct_human_text':read(R/'SCOPE.json')['direct_human_text']}
    (R/'reports/ACTIVE_CONTINUATION.json').write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')
    latest.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8');print(json.dumps({'engineering_pointer_updated':True,'tracked_session':79370}))
if __name__=='__main__':main()
