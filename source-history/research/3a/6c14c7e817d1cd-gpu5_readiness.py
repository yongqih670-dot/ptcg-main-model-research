"""Light read-only boundary probe; no full project walk while resources block."""
import datetime,json,shlex,subprocess,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CODE="import subprocess,json; q=subprocess.run(['nvidia-smi','-i','5','--query-gpu=uuid,memory.total,memory.used','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True); a=[x.strip() for x in q.stdout.split(',')]; print(json.dumps({'uuid':a[0],'total_MiB':int(a[1]),'used_MiB':int(a[2])}))"
def inspect():
    began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
    try:
        cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=12,check=True);row=json.loads(result.stdout)
        if row['uuid']!='GPU-00000000-0000-0000-0000-12b9377cbe7e' or row['total_MiB']!=49140:raise ValueError('Frozen GPU5 hardware changed')
        return row['used_MiB']<=3072 and row['total_MiB']-row['used_MiB']>=20480
    finally:
        receipt={'aggregation_id':'framework-v7-light-GPU5-probe-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual bounded read-only GPU5 memory/identity check; no full census or GPU allocation; boundary waiting excluded.','science_credit':0}
        with (ROOT/'reports'/('preparation-light-GPU5-probe-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
