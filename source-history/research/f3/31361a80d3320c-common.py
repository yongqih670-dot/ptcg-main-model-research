import datetime,hashlib,json,pathlib,shlex,time,uuid
R=pathlib.Path(__file__).resolve().parent;P=R.parents[4];PARENT=R.parent/'v19_20261109_cpu_archive_completion';ORIGINAL=R.parent/'v18_20261109_log_archive_acceptance'
SSH=['ssh','-v','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1']
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(p,v):
    with pathlib.Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def stamp():return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
def paid():return sum(read(p)['seconds'] for p in (R/'reports').glob('CPU-*.json') if 'seconds' in read(p))
def charge(label,seconds,method,**kw):save(R/'reports'/('CPU-'+label+'-'+stamp()+'.json'),{'kind':'CPU','seconds':seconds,'method':method,'science_credit':0,**kw})
def guard(reserve=0):
    for n,h in read(R/'SCOPE.json')['bindings'].items():assert sha(P/n)==h,('Parent binding changed',n)
    assert paid()+reserve<=1800,'CPU total cap including wait/retry/archive/seal'
    if (R/'reports/STOP.json').exists():raise RuntimeError('Bounded scope already closed')
    f=R/'reports/SOURCE_FREEZE.json'
    if f.exists():
        for n,h in read(f).items():assert sha(R/n)==h
