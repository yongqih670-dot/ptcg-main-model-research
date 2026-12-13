"""Read-only stopped-invocation proof and metadata. Never reruns acceptance."""
import inspect,json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.terminal_journal import journal_terminal
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];rid='20261026T174645Z_hdd2-CPU-metadata-repair_20549a';run=root/'runs'/rid
s=read_json(root/'research/autonomy/state.json')
if s.get('active_job'):raise RuntimeError('Collect controller first')
c=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
params={'identity':lease['identity'],'run_id':rid,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
code='P='+repr(params)+'\n'+inspect.getsource(journal_terminal)+r'''
import pathlib,os,json,hashlib,subprocess,time
r=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['run_id'];uid=os.getuid()
for path in [r,r/'jobs',j]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=uid:raise ValueError('Owned real path differs')
if json.loads((r/'.ptcg-owner.json').read_text())!={'project_id':P['project_id'],'uid':uid,'root':str(r)}:raise ValueError('Project marker differs')
if json.loads((j/'identity.json').read_text())!=P['identity']:raise ValueError('Actual acceptance identity differs')
t=json.loads((j/'ticket.json').read_text())
if t['unit']!=P['identity']['unit'] or t['run_id']!=P['run_id'] or t['kind']!='storage_acceptance':raise ValueError('Actual acceptance ticket differs')
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if boot!=P['identity']['host_boot_id']:raise ValueError('Boot changed')
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
q=subprocess.run(['systemctl','--user','show',t['unit'],'--property=LoadState','--property=InvocationID','--property=ExecMainStartTimestampMonotonic','--property=ActiveState','--property=SubState'],env=env,text=True,capture_output=True,check=True,timeout=10)
props=dict(x.split('=',1) for x in q.stdout.splitlines())
q=subprocess.run(['journalctl','--user','-u',t['unit'],'-n','20','--no-pager','-o','json'],env=env,text=True,capture_output=True,check=True,timeout=12)
if len(q.stdout)>256*1024:raise ValueError('Journal bound exceeded')
events=[json.loads(x) for x in q.stdout.splitlines() if x.startswith('{')];proof=journal_terminal(events,P['identity'],uid,time.time())
files={}
for name in ['acceptance-metrics.json','full-restore.json','fresh-process-restore.json','simulator-check.json','hard-protection.json','CPU-throughput-benchmark.json','environment-adaptation.json','environment-adaptation-chain.json','environment-entrypoint-originals.json','copy-terminal-handoff-proof.json']:
 p=j/name
 if not p.exists():raise ValueError('Required acceptance metadata missing: '+name)
 if p.is_symlink() or p.stat().st_uid!=uid or p.stat().st_size>256*1024:raise ValueError('Metadata bound differs')
 raw=p.read_bytes();files[name]={'data':json.loads(raw),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'terminal_journal':events,'journal_terminal_proof':proof,'files':files,'ticket_sha256':hashlib.sha256((j/'ticket.json').read_bytes()).hexdigest(),'read_only':True}))
'''
v=subprocess.run(ssh_command(c),input=code,text=True,capture_output=True,timeout=40)
if v.returncode:raise RuntimeError(v.stderr[-800:])
a=json.loads(v.stdout);rp=run/'remote-terminal-journal.json'
if rp.exists():raise RuntimeError('Preserve existing authenticated terminal proof')
receipt={**lease,**{k:a[k] for k in ['service_properties','host_boot_id','server_unix','terminal_journal','journal_terminal_proof']},
    'terminal_proof_kind':'exact_invocation_systemd_journal','at':utcnow(),'original_controller_failed_status_and_cost_preserved':True}
atomic_json(rp,receipt);lease.update(terminal_receipt_path=rp.relative_to(root).as_posix(),terminal_receipt_sha256=sha256(rp))
atomic_json(run/'remote-job.json',lease);atomic_json(run/'actual-readonly-acceptance-metadata.json',{'at':utcnow(),**a})
sync_remote_intent(root,s,rid);validate_no_unreconciled_remote(root,s);atomic_json(root/'research/autonomy/state.json',s)
print({'run_id':rid,'same_original_invocation_positive_stopped_journal':True,'actual_CPU_full_restore':a['files']['full-restore.json']['data']['complete'],
    'fresh_process':a['files']['fresh-process-restore.json']['data']['complete'],'CUDA_actually_restored':False,'no_rerun':True})
