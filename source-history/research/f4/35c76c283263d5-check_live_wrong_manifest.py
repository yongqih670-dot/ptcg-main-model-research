"""The exact new owned CPU unit must survive a wrong-manifest stop request."""
import json,pathlib,shlex,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new
from fenced_terminal_support import CODE
def main():
 began=time.monotonic();case='framework-v10-20261108T064723Z-dfc18affa9';folder=ROOT/'reports'/('job-'+case);p=read(folder/'REQUEST.json')
 wrapper="""import io,json,pathlib,subprocess,sys
p=json.loads(sys.stdin.readline(65536));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/p['case'];ticket=json.loads((root/'ticket.json').read_text())
assert ticket['manifest_sha256']==p['real_manifest'] and ticket['kind']=='CPU'
def query():
 s=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,InvocationID,ControlGroup'],capture_output=True,text=True,check=True,timeout=3)
 return dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
before=query();assert before['MainPID']!='0' and before['InvocationID']
bad={k:p[k] for k in ['case','suffix','worker','manifest_sha256','project_id']};assert bad['manifest_sha256']!=p['real_manifest']
sys.stdin=io.StringIO(json.dumps(bad)+'\\n');rejected=False
try:exec(p['fence_code'],{})
except AssertionError:rejected=True
after=query();assert rejected and before==after
print(json.dumps({'status':'PASS','case':p['case'],'wrong_manifest_rejected_before_mutation':True,'same_live_PID_invocation_and_cgroup_survived':True,'before':before,'after':after,'actual_stop_requested':False,'server_files_written':0,'science_credit':0}))
"""
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(wrapper)]
 try:
  result=subprocess.run(command,input=json.dumps({**{k:p[k] for k in ['case','suffix','worker','project_id']},'manifest_sha256':'0'*64,'real_manifest':p['manifest_sha256'],'fence_code':CODE})+'\n',capture_output=True,text=True,timeout=30)
  if result.returncode:
   save_new(ROOT/'reports/ACTUAL_WRONG_MANIFEST_FENCE_ERROR.json',{'returncode':result.returncode,'stderr':result.stderr,'original_CPU_case_retained':True});raise RuntimeError(result.stderr[-2000:])
  proof=json.loads(result.stdout);proof['fence_source_sha256']=sha(ROOT/'fenced_terminal_support.py')
  save_new(ROOT/'reports/ACTUAL_WRONG_MANIFEST_FENCE_REJECTION.json',proof);print(json.dumps(proof))
 finally:save_new(ROOT/'reports/preparation-live-fence-negative.json',{'aggregation_id':'framework-v10-live-fence-negative','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
