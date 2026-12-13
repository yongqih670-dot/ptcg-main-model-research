import datetime,hashlib,json,pathlib,subprocess,shlex,time,uuid
R=pathlib.Path(__file__).resolve().parent;P=R.parents[4];OLD=R.parent/'v17_20261109_monitor_window_repair'
SSH=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1']
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(p,v):
    with pathlib.Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def stamp():return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
def paid():
    return {k:sum(read(p)['seconds'] for p in (R/'reports').glob(k+'-*.json') if 'seconds' in read(p)) for k in ['CPU','GPU']}
def guard(reserve=0):
    scope=read(R/'SCOPE.json')
    for n,h in scope['bindings'].items():assert sha(P/n)==h,('Inherited binding changed',n)
    assert paid()['CPU']+reserve<=scope['CPU_seconds_max']
    if (R/'reports/STOP_LOSS.json').exists():raise RuntimeError('Scope closed; no automatic execution')
def receipt(kind,label,start,**kw):save(R/'reports'/(kind+'-'+label+'-'+stamp()+'.json'),{'kind':kind,'seconds':time.monotonic()-start,'science_credit':0,**kw})
def readonly_rpc(code,payload,label,seconds=20):
    guard(seconds+120);start=time.monotonic();name=label+'-'+stamp();folder=R/'reports'/name;folder.mkdir()
    save(folder/'request.json',payload)
    try:
        with (folder/'stdout').open('xb') as out,(folder/'stderr').open('xb') as err:
            q=subprocess.run([*SSH,'/usr/bin/python3','-B','-c',shlex.quote(code)],input=(json.dumps(payload)+'\n').encode(),stdout=out,stderr=err,timeout=seconds)
        save(folder/'transport.json',{'returncode':q.returncode,'source_code_sha256':hashlib.sha256(code.encode()).hexdigest()})
        if q.returncode:raise RuntimeError('Read-only RPC failed '+str(q.returncode)+': '+(folder/'stderr').read_text(encoding='utf-8',errors='replace')[-1000:])
        return json.loads((folder/'stdout').read_text(encoding='utf-8'))
    finally:receipt('CPU',label,start,method='Actual bounded read-only RPC including any failure; no waiting exemption')
