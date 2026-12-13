"""Read-only identity-bound terminal archive metadata; no server writes."""
import argparse,inspect,json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.server_archive import terminal_proven
from ptcg_lab.terminal_journal import journal_terminal,journal_failed_exit

ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--terminal-receipt');args=ap.parse_args()
p=Path(__file__).resolve().parents[1];run=(p/'runs'/args.run).resolve()
if run.parent!=p/'runs':raise ValueError('Source run escaped')
c=read_json(run/'config.json');receipt=run/(args.terminal_receipt or 'remote-terminal.json')
if receipt.resolve().parent!=run:raise ValueError('Receipt path escaped source')
terminal=read_json(receipt)
parameters={'source_run_id':run.name,'identity':terminal['identity'],'prior':terminal['service_properties'],'manifest_sha256':sha256(run/'remote-training-manifest.json'),
    'failed_exit_journal':terminal.get('terminal_proof_kind')=='exact_invocation_systemd_failed_exit_journal','journal_terminal_proof':terminal.get('journal_terminal_proof')}
code='P='+repr(parameters)+'\n'+inspect.getsource(journal_terminal)+'\n'+inspect.getsource(journal_failed_exit)+'\n'+inspect.getsource(terminal_proven)+r'''
import pathlib,os,json,hashlib,time,shutil,subprocess
r=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=r/'jobs'/P['source_run_id'];uid=os.getuid()
for path in [r,r/'jobs',job]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=uid:raise ValueError('Owner/realpath differs')
if json.loads((job/'identity.json').read_text())!=P['identity'] or hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Original source identity differs')
t=json.loads((job/'ticket.json').read_text());env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
v=subprocess.run(['systemctl','--user','show',t['unit'],'--property=LoadState','--property=InvocationID','--property=ExecMainStartTimestampMonotonic','--property=ActiveState','--property=SubState'],env=env,text=True,capture_output=True,check=True,timeout=10)
properties=dict(line.split('=',1) for line in v.stdout.splitlines() if '=' in line)
journal=None
if P.get('journal_terminal_proof'):
 v=subprocess.run(['journalctl','--user','-u',t['unit'],'-n','20','--no-pager','-o','json'],env=env,text=True,capture_output=True,check=True,timeout=12)
 if len(v.stdout)>256*1024:raise ValueError('Own journal metadata envelope exceeded')
 journal=[json.loads(line) for line in v.stdout.splitlines() if line.startswith('{')]
 parser=journal_failed_exit if P.get('failed_exit_journal') else journal_terminal
 if parser(journal,P['identity'],uid,time.time())!=P['journal_terminal_proof']:raise ValueError('Exact failed journal proof differs')
if not terminal_proven(properties,P['identity'],t['deadline_unix'],P['prior'],time.time(),journal,uid,P.get('failed_exit_journal',False)):raise ValueError('Exact terminal source not currently admissible')
rows=[]
for path in job.rglob('*'):
 relative=path.relative_to(job)
 if relative.parts[0] in ('control','stage','requests','acks','evictions','receipts') or not path.is_file():continue
 s=path.stat()
 if path.is_symlink() or s.st_uid!=uid or r not in path.resolve().parents:raise ValueError('Archive source path/owner differs')
 rows.append({'path':relative.as_posix(),'bytes':s.st_size,'identity':[s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns]})
required={n:hashlib.sha256((job/n).read_bytes()).hexdigest() for n in ['training-manifest.raw.json','checkpoint-commits/index.json','progress.json','payload-config.json','training-updates.json']}
print(json.dumps({'owner_uid':uid,'file_count':len(rows),'bytes':sum(a['bytes'] for a in rows),'max_file_bytes':max(a['bytes'] for a in rows),'free_bytes':shutil.disk_usage(r).free,'rows':rows,'read_only_metadata_only':True,'required_hashes':required}))
'''
v=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,timeout=35)
if v.returncode:raise RuntimeError('Read-only terminal inventory failed: '+v.stderr[-600:])
data={'at':utcnow(),'source_run_id':run.name,'actual':json.loads(v.stdout)}
dest=p/'research/autonomy/engineering'/('terminal-archive-inventory-'+run.name+'.json')
if dest.exists():raise ValueError('Existing exact inventory is immutable')
atomic_json(dest,data)
print({'evidence':str(dest),'files':data['actual']['file_count'],'raw_bytes':data['actual']['bytes'],'max_file_bytes':data['actual']['max_file_bytes'],'server_writes':False})

