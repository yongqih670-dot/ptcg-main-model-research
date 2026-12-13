"""First of at most two local correction batches; no job starts here."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with (R/'reports/DEVELOPMENT_BATCH_1_START.json').open('x',encoding='utf-8') as f:json.dump({'batch':1,'before':{p.name:sha(p) for p in R.glob('*.py')},'old_defect_evidence':'../v23_20261109_local_repair_continuation/reports/READONLY_CONTROLLER_IMPORT_DIAGNOSIS.json','changes':'Production bootstrap, CPU-only mode, common original/timing/cleanup consumers, truthful local Session identity; no model/native/PPO changes'},f,indent=2)
p=R/'round_controller.py';s=p.read_text(encoding='utf-8');old='from round_scope import ROOT,PROJECT,read,sha,save,authority,protocol_check,latch'
new="""# The production entry, not the test harness, owns the dependency bootstrap.
import os
_ENTRY_ROOT=pathlib.Path(__file__).resolve().parent
_ENTRY_PROJECT=_ENTRY_ROOT.parents[4]
if __name__=='__main__':
 os.environ['CUDA_VISIBLE_DEVICES']=''
 if len(sys.argv)<2 or sys.argv[1] not in ['--cpu-control-check','--cpu-control-serve']:
  raise SystemExit('CPU_ONLY_CAPABILITY: this delivery cannot launch GPU, SSH, science or B cases')
sys.path.insert(0,str(_ENTRY_PROJECT))
from round_scope import ROOT,PROJECT,read,sha,save,authority,protocol_check,latch"""
assert old in s;s=s.replace(old,new,1);s=s.replace('def main():\n',"def main():\n raise PermissionError('CPU_ONLY_CAPABILITY: legacy GPU dispatch disabled in this delivery')\n",1)
s=s.replace("if __name__=='__main__':main()", "if __name__=='__main__':\n from cpu_control_entry import dispatch\n dispatch(sys.argv[1:])")
p.write_text(s,encoding='utf-8')
p=R/'session.py';s=p.read_text(encoding='utf-8');s=s.replace('whole_limit=600,hello_limit=20):','whole_limit=600,hello_limit=20,expected_uid=1005,transport_kind="SSH"):');s=s.replace("'SSH_processes_started':1", "'SSH_processes_started':1 if transport_kind=='SSH' else 0,'transport_kind':transport_kind,'local_processes_started':1")
s=s.replace("hello['uid']==1005", "hello['uid']==expected_uid");p.write_text(s,encoding='utf-8')
p=R/'case_evidence.py';s=p.read_text(encoding='utf-8');s=s.replace('from performance_legacy import validate_complete,read_job_report','from performance_legacy import validate_complete,read_job_report\nfrom control_lifecycle import required_clock')
old=" end_ns=time.monotonic_ns();seconds=(end_ns-start_ns)/1e9\n if not math.isfinite(seconds) or seconds<=0:raise ValueError('Same-controller monotonic timer missing')"
new=" end_ns,seconds=required_clock(start_ns,dict(originals_verified=True,archive_durable=True,application_terminal=True,session_closed=cost['terminal_proven'],terminal_proven=fee_terminal(folder),cleanup_complete=True,native_exit=int(raw['terminal']['ExecMainStatus'])))"
assert old in s;s=s.replace(old,new);s=s.replace('def complete_required(',"def fee_terminal(folder):return read(folder/'receipt.json')['terminal_proven']\n\ndef complete_required(",1);p.write_text(s,encoding='utf-8')
p=R/'serial_case_archive.py';s=p.read_text(encoding='utf-8');s=s.replace('from bounded_cpu_client import verify_original,proof_size','from bounded_cpu_client import verify_original,proof_size\nfrom control_originals import verify_catalog_original\nfrom control_lifecycle import cleanup_call')
s=s.replace("if h not in self.verified:verify_original(self.index[h],h);self.verified.add(h)","if h not in self.verified:verify_catalog_original(self.index[h],row);self.verified.add(h)")
s=s.replace("            try:self.sink.close_partial()\n            except BaseException as error:cleanup.append({'sink_cleanup':str(error)})", "            cleanup_call(cleanup,'sink_close',self.sink.close_partial)")
s=s.replace("            if self.terminal and read(self.lock)==self.owner:self.lock.unlink()", "            def release_lock():\n                if self.terminal and read(self.lock)==self.owner:self.lock.unlink()\n            cleanup_call(cleanup,'lock_release',release_lock)\n            if cleanup and primary is None:raise RuntimeError('Archive cleanup failed: '+str(cleanup))")
p.write_text(s,encoding='utf-8')
print('DEVELOPMENT_BATCH_1_IMPLEMENTATION_APPLIED')
