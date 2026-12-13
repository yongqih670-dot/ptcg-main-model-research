"""Collected engineering service: positive original manager stop evidence only."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
from ptcg_lab.terminal_journal import journal_terminal
from ptcg_lab.server_boundary_audit import ssh_command
RID='20261103T042930Z_tr16-net-cpu_c80246';run=R/'runs'/RID
lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
code='P='+repr(lease)+r'''
import os,json,sys,time,subprocess
from pathlib import Path
j=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/P['run_id'];assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
assert json.loads((j/'identity.json').read_text())==P['identity']
sys.path.insert(0,str(j/'control'));from ptcg_lab import systemd_job,terminal_journal
props=systemd_job.inspect_service(P['unit']);assert props['LoadState']=='not-found' and not props['ControlGroup']
print(json.dumps({'server_unix':time.time(),'service_properties':props,'events':terminal_journal.read_journal(dict(P['identity'],unit=P['unit']))}))
'''
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=35)
if x.returncode:raise RuntimeError(x.stderr[-1500:])
actual=json.loads(x.stdout);proof=journal_terminal(actual['events'],lease['identity'],1005,actual['server_unix'])
receipt=dict(lease,at=utcnow(),host_boot_id=lease['identity']['host_boot_id'],server_unix=actual['server_unix'],
 service_properties=actual['service_properties'],terminal_proof_kind='exact_invocation_systemd_journal',terminal_journal=actual['events'],journal_terminal_proof=proof)
path=run/'remote-terminal-journal.json';assert not path.exists();atomic_json(path,receipt)
lease.update(terminal_receipt_path=path.relative_to(R).as_posix(),terminal_receipt_sha256=sha256(path));atomic_json(run/'remote-job.json',lease)
s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job');sync_remote_intent(R,s,RID);validate_no_unreconciled_remote(R,s)
s.update(current_phase='TR16_CPU_transport_status_fix_ready',updated_at=utcnow(),next_action='Preserve failed CPU raw4. Reattachment admit initialization fixed; original same-kernel chunk/ACK/attachment loss evidence retained. Additional full CPU acceptance raw requires bounded authority because engineering4/4 and one attempt each are exhausted.')
atomic_json(R/'research/autonomy/state.json',s)
c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=s['forward_phases']['TR16'],budget_snapshot=s['budget_used'],remote_job=s['remote_job'],active_run_id=None)
atomic_json(R/'research/autonomy/latest-continuation.json',c)
print(json.dumps({'exact_manager_terminal_verified':True,'run_id':RID,'original_failed_attempt_unchanged':True,'raw_unchanged':True}))
