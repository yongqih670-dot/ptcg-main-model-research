"""Bounded owned namespace only; no science, no global/other-user changes."""
import base64,hashlib,json,os,pathlib,resource,signal,subprocess,sys,time
ROOT=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
OTHER=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')
PROJECT_ID='00000000-0000-0000-0000-4000ec5b6d9f'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2);f.flush();os.fsync(f.fileno())
def props(unit):
    q=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID,ActiveState,Result,ExecMainStatus,ExecMainCode'],capture_output=True,text=True,timeout=5)
    return dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s)
def total(path):
    n=0
    for directory,dirs,files in os.walk(path,followlinks=False):
        for name in files:n+=(pathlib.Path(directory)/name).lstat().st_size
    return n
def owned():
    assert ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid()==1005
    assert json.loads((ROOT/'.ptcg-owner.json').read_text())=={'root':str(ROOT),'uid':1005,'project_id':PROJECT_ID}
def probe():
    owned();sizes=[total(ROOT),total(OTHER)];fs=os.statvfs(ROOT)
    mem={s.split(':',1)[0]:int(s.split()[1])*1024 for s in pathlib.Path('/proc/meminfo').read_text().splitlines() if s.split(':',1)[0] in ['MemAvailable','MemTotal']}
    lease=json.loads((ROOT/'control/lease.json').read_text());old=props(lease['unit'])
    if old.get('MainPID')!='0' or old.get('ControlGroup'):raise RuntimeError('Registered original service is still active')
    q=subprocess.run(['systemctl','--user','list-units','--state=running','--no-legend','--plain','ptcg-*'],capture_output=True,text=True,timeout=5,check=True)
    if q.stdout.strip():raise RuntimeError('Another owned project task active: '+q.stdout[:1000])
    return {'at_unix':time.time(),'logical_bytes':sizes,'total_logical_bytes':sum(sizes),'physical_free_bytes':fs.f_bavail*fs.f_frsize,'root_devices':[ROOT.stat().st_dev,OTHER.stat().st_dev],'host_memory':mem,'original_lease_terminal':old,'active_ptcg_units':q.stdout,'server_files_written':0}
def run(P,kind):
    owned();case=ROOT/'engineering'/P['case'];assert case.resolve()==case and case.stat().st_uid==1005
    packet=case/'packet';manifest=json.loads((case/'manifest.json').read_text())
    assert sha(case/'manifest.json')==P['manifest_sha256']
    for row in manifest:assert sha(packet/row['path'])==row['sha256']
    unit='ptcg-monitor-v17-'+P['case'][-10:]+'-'+kind.lower()+'.service'
    if (case/('ticket-'+kind+'.json')).exists():raise RuntimeError('Single attempt already registered; never restart')
    if kind=='GPU':
        pre=json.loads((packet/'preflight/result.json').read_text());assert pre['status']=='PASS'
        assert time.time()-(case/'result-CPU.json').stat().st_mtime<300
        assert pre['metrics']['coverage']>=.99 and pre['metrics']['maximum_gap_seconds']<=5
        # Fresh complete inventory, not merely yesterday's readiness.
        sys.path.insert(0,str(packet))
        from window_sensor import Audit,capture
        assert not capture(time.monotonic()+5,None,Audit())['owned_processes']
    cpus=sorted(os.sched_getaffinity(0))[:1];runtime=500 if kind=='CPU' else 1120
    ticket={'case':P['case'],'kind':kind,'unit':unit,'GPU_index':4 if kind=='GPU' else None,
            'GPU_uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e' if kind=='GPU' else None,
            'attempt':1,'science_credit':0,'maximum_seconds':runtime,'manifest_sha256':P['manifest_sha256'],
            'CPU_affinity':cpus,'CPU_quota_percent':100,'MemoryMax_bytes':8*2**30,'TasksMax':64,'created_unix':time.time()}
    save(case/('ticket-'+kind+'.json'),ticket)
    command=['systemd-run','--user','--unit='+unit,'--wait','--pipe','--quiet','--property=Type=exec','--property=CPUQuota=100%',
        '--property=AllowedCPUs='+str(cpus[0]),'--property=MemoryMax='+str(8*2**30),'--property=TasksMax=64',
        '--property=RuntimeMaxSec='+str(runtime),'--property=TimeoutStopSec=3','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=NoNewPrivileges=yes',
        '--setenv=CUDA_VISIBLE_DEVICES='+('4' if kind=='GPU' else ''),'--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1',
        str(ROOT/'.venv/bin/python'),'-I','-B',str(packet/('cpu_entry.py' if kind=='CPU' else 'gpu_entry.py'))]
    began=time.monotonic();child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    time.sleep(.5);initial=props(unit);save(case/('initial-'+kind+'.json'),initial)
    try:out,err=child.communicate(timeout=runtime+10)
    except subprocess.TimeoutExpired:
        current=props(unit)
        if current.get('InvocationID')==initial.get('InvocationID') and current.get('InvocationID'):
            subprocess.run(['systemctl','--user','stop',unit],capture_output=True,timeout=8)
        child.kill();out,err=child.communicate(timeout=2)
    final=props(unit);cgroup=initial.get('ControlGroup');members=[]
    if cgroup:
        path=pathlib.Path('/sys/fs/cgroup')/cgroup.lstrip('/')
        if path.exists():
            for p in path.rglob('cgroup.procs'):members.extend(p.read_text().split())
            if (path/'cgroup.procs').exists():members.extend((path/'cgroup.procs').read_text().split())
    (case/('unit-'+kind+'.stdout')).write_bytes(out);(case/('unit-'+kind+'.stderr')).write_bytes(err)
    result={'kind':kind,'unit':unit,'returncode':child.returncode,'wall_seconds':time.monotonic()-began,'initial':initial,'final':final,
            'independently_empty_original_cgroup':bool(cgroup) and not members,'cgroup_members':members,'science_credit':0}
    save(case/('result-'+kind+'.json'),result);return result
def main():
    P=json.loads(sys.stdin.readline(2**20));stage=P['stage']
    signal.alarm({'probe':150,'deploy':30,'CPU':530,'GPU':1150,'archive':120}[stage])
    resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    owned()
    if stage=='probe':result=probe()
    else:
        assert P['case'].startswith('monitor-v17-') and '/' not in P['case'] and '..' not in P['case']
        case=ROOT/'engineering'/P['case']
        if stage=='deploy':
            assert time.time()-P['probe']['at_unix']<300
            assert P['probe']['total_logical_bytes']+96*2**20<240*2**30 and P['probe']['physical_free_bytes']-96*2**20>=20*2**30
            case.mkdir(mode=0o700);packet=case/'packet';packet.mkdir();(packet/'reports').mkdir()
            manifest=[]
            for row in P['files']:
                name=row['path'];assert pathlib.PurePosixPath(name).name==name and (name.endswith('.py') or name=='SCOPE.json')
                data=base64.b64decode(row['data'],validate=True);assert len(data)<=100000 and hashlib.sha256(data).hexdigest()==row['sha256']
                with (packet/name).open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                manifest.append({k:v for k,v in row.items() if k!='data'})
            save(case/'manifest.json',manifest);result={'manifest_sha256':sha(case/'manifest.json'),'case':P['case'],'server_source_bytes':sum(r['bytes'] for r in manifest)}
        elif stage in ('CPU','GPU'):result=run(P,stage)
        else:
            assert case.resolve()==case and case.stat().st_uid==1005
            for kind in ('CPU','GPU'):
                t=case/('ticket-'+kind+'.json')
                if t.exists():
                    prop=props(json.loads(t.read_text())['unit']);assert prop.get('MainPID')=='0' and not prop.get('ControlGroup')
            files=[];size=0
            for p in sorted(case.rglob('*')):
                if p.is_dir():continue
                assert not p.is_symlink() and p.stat().st_uid==1005
                before=p.stat();data=p.read_bytes();after=p.stat();assert (before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns)
                size+=len(data);assert size<=64*2**20
                files.append({'path':p.relative_to(case).as_posix(),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode(),'inode':before.st_ino,'mtime_ns':before.st_mtime_ns})
            # Independently re-enumerate and hash ALL originals after reading the first census.
            final=[{'path':p.relative_to(case).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p),'inode':p.stat().st_ino,'mtime_ns':p.stat().st_mtime_ns} for p in sorted(case.rglob('*')) if p.is_file()]
            assert final==[{k:v for k,v in row.items() if k!='data'} for row in files]
            result={'files':files,'final_census':final,'total_bytes':size,'server_originals_retained':True}
    print(json.dumps(result,separators=(',',':')),flush=True)
if __name__=='__main__':main()
