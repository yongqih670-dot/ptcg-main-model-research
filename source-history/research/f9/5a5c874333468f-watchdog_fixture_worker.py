"""Actual owned Linux process termination on expired reliable clock."""
import json,os,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.live();r.guard();work=r.ROOT/r.TICKET['case'];work.mkdir()
stamp={'run_id':r.TICKET['case'],'unit':r.TICKET['unit'],'invocation':os.environ['INVOCATION_ID'],'generation':0,'completed_monotonic':time.monotonic()-801}
(work/'reliable-ACK.json').write_text(json.dumps(stamp))
started=time.monotonic()
result=subprocess.run([sys.executable,'-I','-B',str(r.ROOT/'checkpoint_watchdog.py'),'--negative-fixture'],capture_output=True,text=True,timeout=10)
(work/'watchdog.stdout').write_text(result.stdout);(work/'watchdog.stderr').write_text(result.stderr)
proof=json.loads((r.ROOT/'watchdog-failure.json').read_text())
if result.returncode==0 or proof['reason']!='800s reliable full-ACK completion bound':raise ValueError('Expired clock was not rejected')
if (Path('/proc')/str(proof['owned_child_pid'])).exists():raise ValueError('Expired clock left owned child alive')
checks=subprocess.run([sys.executable,'-I','-B',str(r.ROOT/'linux_checks_worker.py')],capture_output=True,text=True,timeout=120)
(work/'linux-checks.stdout').write_text(checks.stdout);(work/'linux-checks.stderr').write_text(checks.stderr)
if checks.returncode:raise RuntimeError('Actual Linux regressions failed: '+checks.stderr[-4000:])
regressions=json.loads((r.ROOT/'linux-checks/results.json').read_text())
r.write_summary({'status':'PASS','actual_owned_child_terminated':True,'original800s_bound_unchanged':True,'injected_stamp_age_seconds':801,'actual_elapsed_seconds':time.monotonic()-started,'proof':proof,'linux_dynamic_checks':regressions,'all_failure_evidence_retained':True})
