"""Prove the exact rejected CPU case never created a server root or unit."""
import datetime,json,pathlib,shlex,subprocess,sys,time
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
CODE=r'''
import json,os,pathlib,signal,subprocess,sys
signal.alarm(20);p=json.loads(sys.stdin.readline(65536));project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert project.resolve()==project and not project.is_symlink() and project.stat().st_uid==os.getuid()
assert json.loads((project/'.ptcg-owner.json').read_text())=={'root':str(project),'uid':os.getuid(),'project_id':p['project_id']}
case=p['case'];assert case=='framework-v10-20261108T072813Z-d798d13130'
target=project/'engineering'/case;assert not target.exists() and not target.is_symlink()
unit='ptcg-framework-v10-'+p['suffix']+'.service'
q=subprocess.run(['systemctl','--user','show',unit,'--property=LoadState,MainPID,ControlGroup'],capture_output=True,text=True,timeout=5)
props=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
assert props.get('LoadState')=='not-found' and props.get('MainPID')=='0' and not props.get('ControlGroup')
group=pathlib.Path('/sys/fs/cgroup/user.slice')/('user-'+str(os.getuid())+'.slice')/('user@'+str(os.getuid())+'.service')/'app.slice'/unit
assert not group.exists()
print(json.dumps({'status':'PROVEN_PRE_WRITE_CPU_REJECTION_NO_SERVER_JOB','case':case,'manifest_sha256':p['manifest_sha256'],'server_case_root_absent':True,'unit_never_present_now':props,'owned_cgroup_absent':True,'server_data_bytes_created':0,'server_files_written':0,'science_credit':0}))
'''
def main():
 began=time.monotonic();case='framework-v10-20261108T072813Z-d798d13130';folder=ROOT/'reports'/('job-'+case);req=read(folder/'REQUEST.json')
 assert req['kind']=='CPU' and 'CPU whole-job1800s bound differs' in (folder/'SSH_PREINITIALIZE-1.stderr').read_text(encoding='utf-8')
 assert not read(folder/'receipt.json')['terminal_proven']
 lock=PROJECT/'research/autonomy/job.lock';owner=read(lock);assert owner['case']==case
 try:
  proc=psutil.Process(owner['pid'])
  assert proc.create_time()!=owner['created'],'Original CPU launcher still exists'
 except psutil.NoSuchProcess:pass
 cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
 try:
  result=subprocess.run(cmd,input=json.dumps({k:req[k] for k in ['case','suffix','manifest_sha256','project_id']})+'\n',capture_output=True,text=True,timeout=30)
  if result.returncode:raise RuntimeError(result.stderr[-2000:])
  proof=json.loads(result.stdout);proof.update(original_fee_sha256=sha(folder/'receipt.json'),original_terminal_false_receipt_preserved=True,native_service_exitcode=None,original_SSH_protocol_rejection_stderr_sha256=sha(folder/'SSH_PREINITIALIZE-1.stderr'),at=datetime.datetime.now(datetime.timezone.utc).isoformat())
  save_new(folder/'PRE_WRITE_REJECTION_TERMINAL_RECONCILIATION.json',proof)
  assert read(lock)==owner and lock.resolve().is_relative_to(PROJECT.resolve());lock.unlink()
  print(json.dumps(proof))
 finally:save_new(ROOT/'reports/preparation-CPU-prewrite-absence-reconciliation.json',{'aggregation_id':'framework-v10-CPU-prewrite-absence-reconciliation','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
