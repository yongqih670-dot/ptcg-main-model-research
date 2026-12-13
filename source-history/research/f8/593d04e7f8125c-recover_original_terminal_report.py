"""Read the original failed report byte-for-byte; no outcome is rewritten."""
import base64,hashlib,json,pathlib,shlex,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new
CASE='framework-v8-20261108T030742Z-83125c5af8'
CODE=r'''
import base64,hashlib,json,os,pathlib,signal,subprocess,sys
signal.alarm(20);p=json.loads(sys.stdin.readline(65536));case=p['case'];root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/case
assert case=='framework-v8-20261108T030742Z-83125c5af8' and root.resolve()==root and root.stat().st_uid==os.getuid()
ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==case and ticket['manifest_sha256']==p['manifest_sha256'] and ticket['science_credit']==0
q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,InvocationID,ControlGroup,Result,ExecMainStatus'],capture_output=True,text=True,check=True,timeout=5)
terminal=dict(line.split('=',1) for line in q.stdout.splitlines() if '=' in line);assert terminal['MainPID']=='0' and not terminal['ControlGroup'] and terminal['InvocationID']==p['InvocationID']
rows=[]
for name in ['result.json','packet/shared-load-summary.json','packet/watchdog-terminal.json','packet/phase-timing-main.json','packet/'+case+'/reliable-ACK.json','packet/'+case+'/framework-v2-cadence.jsonl','packet/'+case+'/recovery-v2.json']:
 path=root/name;assert path.resolve().is_relative_to(root) and not path.is_symlink();before=path.stat();assert before.st_size<=4*2**20
 data=path.read_bytes();after=path.stat();assert (before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
 rows.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()})
print(json.dumps({'terminal':terminal,'rows':rows,'server_files_written':0}))
'''
def main():
    folder=ROOT/'reports'/('job-'+CASE);request=read(folder/'REQUEST.json');fence=read(folder/'failed-exchange-terminal.json');began=time.monotonic()
    command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        result=subprocess.run(command,input=json.dumps({'case':CASE,'manifest_sha256':request['manifest_sha256'],'InvocationID':fence['before']['InvocationID']})+'\n',capture_output=True,text=True,timeout=30)
        if result.returncode:raise RuntimeError(result.stderr[-2000:])
        proof=json.loads(result.stdout);target=folder/'original-terminal-metadata';target.mkdir()
        for row in proof['rows']:
            data=base64.b64decode(row.pop('data'),validate=True);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
            path=target/pathlib.PurePosixPath(row['path']);path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as handle:handle.write(data)
            if row['path']=='result.json':
                with (folder/'terminal-report.json').open('xb') as handle:handle.write(data)
        report=read(folder/'terminal-report.json');assert report['returncode']==1 and report['terminal']['MainPID']=='0' and not report['terminal']['ControlGroup']
        save_new(folder/'ORIGINAL_TERMINAL_REPORT_RECOVERY.json',{'status':'ORIGINAL_FAILED_BYTES_RECOVERED','original_report_sha256':sha(folder/'terminal-report.json'),'proof':proof,'original_failure_retained':True,'no_measurement_restarted':True,'science_credit':0})
        print(json.dumps({'original_returncode':report['returncode'],'original_report_sha256':sha(folder/'terminal-report.json'),'terminal':report['terminal'],'stderr':report['stderr'][-2000:]}))
    finally:save_new(ROOT/'reports/preparation-original-terminal-report-recovery.json',{'aggregation_id':'framework-v8-original-terminal-report-recovery','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
