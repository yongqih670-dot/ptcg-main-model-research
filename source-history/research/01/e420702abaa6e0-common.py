import datetime,hashlib,json,pathlib,shlex,subprocess,time,uuid
R=pathlib.Path(__file__).resolve().parent;P=R.parents[4];OLD=R.parent/'v18_20261109_log_archive_acceptance'
SSH=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1']
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(p,v):
    with pathlib.Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def stamp():return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
def paid():return sum(read(p)['seconds'] for p in (R/'reports').glob('CPU-*.json') if 'seconds' in read(p))
def guard(reserve=0):
    scope=read(R/'SCOPE.json')
    for name,h in scope['bindings'].items():assert sha(P/name)==h,('Old binding changed',name)
    frozen=R/'reports/SOURCE_FREEZE.json'
    if frozen.exists():
        for name,h in read(frozen).items():assert sha(R/name)==h,('Frozen CPU transport source changed',name)
    assert paid()+reserve<=1800,'Original CPU phase cap, no reset'
    if (R/'reports/STOP.json').exists():raise RuntimeError('This bounded CPU scope has stopped')
def charge(label,seconds,method,**kw):save(R/'reports'/('CPU-'+label+'-'+stamp()+'.json'),{'kind':'CPU','seconds':seconds,'method':method,'science_credit':0,**kw})
def register_connection(logical_id,attempt,limit,extra_connection=None):
    guard(limit+120)
    entries=list((R/'reports').glob('connection-*.json'));assert len(entries)<10
    previous=[read(p) for p in entries]
    extra=bool(attempt) if extra_connection is None else extra_connection
    if extra:assert sum(bool(v.get('extra_connection',v['attempt'])) for v in previous)<2,'At most two extra connections in the phase'
    if attempt:
        assert attempt==1,'At most one recovery per request'
        assert any(v['logical_id']==logical_id and v['attempt']==0 for v in previous)
    folder=R/'reports'/('conn-'+str(len(entries)).zfill(2)+'-'+stamp());folder.mkdir()
    save(R/'reports'/('connection-'+str(len(entries)).zfill(2)+'.json'),{'logical_id':logical_id,'attempt':attempt,'extra_connection':extra,'whole_seconds_max':limit,'folder':str(folder)})
    return folder
