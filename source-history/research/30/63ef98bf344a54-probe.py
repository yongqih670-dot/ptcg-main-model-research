from common import *
CODE=r'''
import json,os,pathlib,signal,subprocess,time
signal.alarm(12)
p=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert p.resolve()==p and p.stat().st_uid==os.getuid()==1005
assert json.loads((p/'.ptcg-owner.json').read_text())=={'root':str(p),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
q=subprocess.run(['systemctl','--user','list-units','--state=running','--no-legend','--plain','ptcg-*'],capture_output=True,text=True,timeout=3,check=True)
assert not q.stdout.strip(),'Another owned job active; no interference'
print(json.dumps({'status':'READ_ONLY_CONNECTION_READY','uid':os.getuid(),'at_unix':time.time(),'active_ptcg_units':q.stdout,'server_files_written':0}))
'''
if __name__=='__main__':
    try:
        result=readonly_rpc(CODE,{},'connection-probe');save(R/'reports/CONNECTION_READY.json',result);print(json.dumps(result))
    except BaseException as e:
        save(R/'reports/CONNECTION_NOT_READY.json',{'status':'ENVIRONMENT_NOT_READY','error':str(e),'GPU_started':False});raise
