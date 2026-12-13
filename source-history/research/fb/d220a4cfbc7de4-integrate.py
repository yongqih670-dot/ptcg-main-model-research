"""Local source composition only; no SSH, GPU, or scientific execution."""
import ast,json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PLAN=ROOT.parent/'v21_20261109_B4_reviewable_plan'
V18=ROOT.parent/'v18_20261109_log_archive_acceptance'
V20=ROOT.parent/'v20_20261109_serial_authenticated_archive'
def edit(name,old,new):
    p=ROOT/name;s=p.read_text(encoding='utf-8');assert old in s,(name,old);p.write_text(s.replace(old,new),encoding='utf-8')
plan=json.loads((PLAN/'B4_PROTOCOL_DRAFT.json').read_text(encoding='utf-8'))
for name in ['window_sensor.py','sensor_reference.py','coverage_guard.py','bounded_diagnostics.py','monitor_session.py']:
    shutil.copyfile(V18/name,ROOT/name)
for name in ['session.py','session_server.py']:
    shutil.copyfile(V20/name,ROOT/name)
plan_sha=__import__('hashlib').sha256((PLAN/'B4_PROTOCOL_DRAFT.json').read_bytes()).hexdigest()
for name in ['round_scope.py','remote_job.py']:
    edit(name,"349d566d86c5133e6a607e6375dd75f247b24f5bc231184a38b09c9033965ca3",plan_sha)
    # Both embedded remote validation and local validation use identical caps.
    p=ROOT/name;s=p.read_text();s=s.replace("'CPU_archival_job_seconds_max':600,'CPU_archival_jobs_max':40", "'CPU_archival_job_seconds_max':1800,'CPU_archival_jobs_max':8")
    s=s.replace("'CPU_archival_job_seconds_max': 600, 'CPU_archival_jobs_max': 40", "'CPU_archival_job_seconds_max': 1800, 'CPU_archival_jobs_max': 8")
    p.write_text(s,encoding='utf-8')
edit('activate_budget.py',')!=(77,184,12,8)',')!=(77+5/60,184,12,8)')
edit('activate_budget.py',"'old_CPU':77,","'old_CPU':77+5/60,")
edit('runtime.py',"  from idle_gpu_sensor import capture,interpret\n  sample=interpret(capture(),TICKET['unit'])\n  validate_foreign_sample(sample,time.time())", "  from live_observation import read_live\n  sample=read_live(ROOT/'shared-load-latest.json',TICKET['unit'],os.environ['INVOCATION_ID'])\n  validate_foreign_sample(sample,time.time())")
edit('monitor_session.py','def run_session(worker,out,unit,whole_seconds,command_factory=None,identity=None):','def run_session(worker,out,unit,whole_seconds,command_factory=None,identity=None,publish=None,audit_options=None):')
edit('monitor_session.py',"audit=Audit(out/'query-diagnostics.jsonl.gz');", "audit=Audit(out/'query-diagnostics.jsonl.gz',**(audit_options or {}));")
edit('monitor_session.py',"samples.append(sample);unknown.extend(sample['unknown_intervals'])", "samples.append(sample);unknown.extend(sample['unknown_intervals'])\n        if publish:publish(sample)")
edit('monitor_session.py',"'no_B4_or_PPO_or_science':True", "'engineering_only_no_scientific_credit':True")
edit('session_server.py','min(600,int(params[\'deadline_unix\']-time.time()))','min(1800,int(params[\'deadline_unix\']-time.time()))')
edit('capacity_review.py',"growth=math.ceil(1.3*4*largest)+128*2**20", "growth=math.ceil(1.3*4*largest)+128*2**20+4*128*2**20")
edit('performance.py',"'end_to_end_upper_seconds':10200", "'end_to_end_upper_seconds':12300")
edit('round_controller.py',"if self", "if self") if False else None
# A pure pre-auth retry is centralized in the archive adapter, not per shard.
# All old mathematical/input/environment functions remain byte-identical.
for name in ['full_worker.py','real_inputs.py','full_parity.py','cold_points.py','native_replay.py']:
    shutil.copyfile(ROOT.parent/'v16_20261108_B4_forward'/name,ROOT/name)
    assert (ROOT/name).read_bytes()==(ROOT.parent/'v16_20261108_B4_forward'/name).read_bytes(),name
print('LOCAL_SOURCE_COMPOSITION_COMPLETE')
