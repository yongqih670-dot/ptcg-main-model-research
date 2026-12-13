"""Prospective CPU-only cache alignment; retain the stopped stress case."""
import ast,base64,datetime,hashlib,json,pathlib,shlex,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
CASE='framework-v9-20261108T054706Z-ebd9330d4e'
CODE=r'''
import base64,hashlib,json,os,pathlib,signal,subprocess,sys
signal.alarm(20);p=json.loads(sys.stdin.readline(65536));case=p['case']
assert case=='framework-v9-20261108T054706Z-ebd9330d4e'
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/case
assert root.resolve()==root and root.stat().st_uid==os.getuid() and not root.is_symlink()
ticket=json.loads((root/'ticket.json').read_text());assert ticket['manifest_sha256']==p['manifest_sha256'] and ticket['science_credit']==0
q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5)
terminal=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
assert terminal.get('MainPID')=='0' and not terminal.get('ControlGroup')
group=pathlib.Path('/sys/fs/cgroup/user.slice/user-'+str(os.getuid())+'.slice/user@'+str(os.getuid())+'.service/app.slice')/ticket['unit']
assert not group.exists() or not any(x.read_text().split() for x in group.rglob('cgroup.procs'))
data=(root/'result.json').read_bytes();report=json.loads(data)
assert report['ticket']['case']==case and report['ticket']['manifest_sha256']==p['manifest_sha256'] and report['terminal']['MainPID']=='0' and not report['terminal']['ControlGroup']
print(json.dumps({'data':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest(),'terminal':terminal,'server_files_written':0}))
'''
def main():
    began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
    folder=ROOT/'reports'/('job-'+CASE);req=read(folder/'REQUEST.json')
    stop=read(ROOT/'reports/CPU_UNCACHED_STRESS_STOP_PROOF.json');assert stop['terminal_proven'] and stop['stop_requested']
    command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        result=subprocess.run(command,input=json.dumps({'case':CASE,'manifest_sha256':req['manifest_sha256']})+'\n',capture_output=True,text=True,timeout=30)
        if result.returncode:raise RuntimeError(result.stderr[-2000:])
        proof=json.loads(result.stdout);data=base64.b64decode(proof.pop('data'),validate=True)
        assert hashlib.sha256(data).hexdigest()==proof['sha256']
        with (folder/'terminal-report.json').open('xb') as f:f.write(data)
        save_new(folder/'ORIGINAL_TERMINAL_REPORT_RECOVERY.json',{'status':'STOPPED_CPU_STRESS_ORIGINAL_BYTES_RECOVERED','proof':proof,'intentional_stop':True,'acceptance_PASS':False,'original_fee_sha256':sha(folder/'receipt.json'),'science_credit':0})
        backup=ROOT/'reports/before-cache-alignment';backup.mkdir()
        path=ROOT/'run_job.py';original=path.read_bytes();(backup/'run_job.py').write_bytes(original)
        text=original.decode('utf-8')
        old="if a.worker in ('archive_tail_worker.py','transport_delta_worker.py'"
        assert text.count(old)==1
        text=text.replace(old,"if a.worker in ('transport_delta_worker.py'")
        ast.parse(text);path.write_text(text,encoding='utf-8')
        old_protocol=read(ROOT/'reports/CPU_TAIL_ACCEPTANCE_PROTOCOL.json')
        protocol=dict(old_protocol)
        protocol.update(at=datetime.datetime.now(datetime.timezone.utc).isoformat(),cache_policy='GENERAL_ORIGINAL_BYTE_ARCHIVAL_WITH_INDEPENDENT_FULL_HASH_VERIFICATION_CPU_ONLY',
                        stopped_uncached_stress_case=CASE,stopped_original_protocol_sha256=sha(ROOT/'reports/CPU_TAIL_ACCEPTANCE_PROTOCOL.json'),
                        stopped_stress_not_a_PASS=True,GPU_performance_cache_not_changed=True)
        protocol['all_source_files']=[{'path':f.relative_to(ROOT).as_posix(),'sha256':sha(f),'bytes':f.stat().st_size} for f in ROOT.rglob('*.py') if not any(x in f.relative_to(ROOT).parts for x in ('reports','__pycache__'))]
        save_new(ROOT/'reports/CPU_TAIL_ACCEPTANCE_PROTOCOL-v2.json',protocol)
        print(json.dumps({'status':'FORWARD_CPU_CACHE_ALIGNED','stopped_case':CASE,'original_server_returncode':json.loads(data)['returncode'],'stopped_fee_seconds':read(folder/'receipt.json')['charged_seconds'],'new_GPU_authority':False,'new_CPU_source_files':len(protocol['all_source_files'])}))
    finally:save_new(ROOT/'reports/preparation-cache-alignment.json',{'aggregation_id':'framework-v9-cache-alignment','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
