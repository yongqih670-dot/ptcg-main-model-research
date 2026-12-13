"""One explicit stage at a time; append-only receipts, no retry or round launch."""
import base64,ctypes,datetime,hashlib,json,os,pathlib,shlex,shutil,subprocess,sys,time,uuid
R=pathlib.Path(__file__).resolve().parent;P=R.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def events():return list((R/'reports').glob('CPU-*.json'))
def consumed():return sum(read(p).get('seconds',0) for p in events())
def verify():
    scope=read(R/'SCOPE.json')
    for path,h in scope['bindings'].items():assert sha(P/path)==h,('Original binding changed',path)
    assert consumed()<1800
    return scope
def local_capacity():
    size=0
    scan=pathlib.Path('\\\\?\\'+str(P)) if os.name=='nt' else P
    for directory,dirs,files in os.walk(scan,followlinks=False):
        for name in files:size+=(pathlib.Path(directory)/name).lstat().st_size
    class M(ctypes.Structure):
        _fields_=[('dwLength',ctypes.c_ulong),('dwMemoryLoad',ctypes.c_ulong)]+[(s,ctypes.c_ulonglong) for s in ['ullTotalPhys','ullAvailPhys','ullTotalPageFile','ullAvailPageFile','ullTotalVirtual','ullAvailVirtual','ullAvailExtendedVirtual']]
    m=M();m.dwLength=ctypes.sizeof(m);assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    row={'logical_bytes':size,'physical_free_bytes':shutil.disk_usage(P).free,'available_RAM_bytes':m.ullAvailPhys}
    assert size+96*2**20<240*2**30 and row['physical_free_bytes']-96*2**20>=20*2**30
    assert m.ullAvailPhys>=8*2**30
    return row
def main():
    if (R/'reports/STOP_LOSS.json').exists():raise RuntimeError('Component scope permanently closed; no automatic new stage or retry')
    stage=sys.argv[1];assert stage in ['probe','deploy','CPU','GPU','archive']
    scope=verify();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
    kind='GPU' if stage=='GPU' else 'CPU';began=time.monotonic();payload={'stage':stage};limit={'probe':180,'deploy':45,'CPU':550,'GPU':1190,'archive':140}[stage]
    if kind=='CPU':assert consumed()+limit+120<=1800
    else:
        assert not (R/'reports/GPU-ATTEMPT.json').exists()
        assert read(R/'reports/CPU-service-result.json')['returncode']==0
        assert read(R/'reports/CPU-service-result.json')['independently_empty_original_cgroup']
        assert consumed()+180<=1800
        save(R/'reports/GPU-ATTEMPT.json',{'kind':'GPU','attempt':1,'whole_seconds_cap':1200,'started_unix':time.time(),'scope_sha256':sha(R/'SCOPE.json'),'one_attempt_no_retry':True})
    request_record=R/'reports'/('request-'+stage+'-'+stamp+'.json')
    code=(R/'remote_control.py').read_text(encoding='utf-8')
    try:
        if stage=='probe':payload['local_capacity']=local_capacity()
        else:
            if stage=='deploy':
                assert not (R/'reports/CASE.json').exists()
                case='monitor-v17-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:10]
                save(R/'reports/CASE.json',{'case':case});payload['probe']=read(R/'reports/probe-result.json')
                names=['window_sensor.py','sensor_reference.py','shared_gpu_policy.py','monitor_session.py','test_window.py','preflight.py','cpu_entry.py','gpu_entry.py','gpu_load.py','SCOPE.json']
                payload['files']=[{'path':n,'bytes':(R/n).stat().st_size,'sha256':sha(R/n),'data':base64.b64encode((R/n).read_bytes()).decode()} for n in names]
                save(R/'reports/FROZEN_SOURCES.json',{n:sha(R/n) for n in names})
            payload['case']=read(R/'reports/CASE.json')['case']
            if stage in ['CPU','GPU']:
                payload['manifest_sha256']=read(R/'reports/deploy-result.json')['manifest_sha256']
                for n,h in read(R/'reports/FROZEN_SOURCES.json').items():assert sha(R/n)==h
        save(request_record,{k:v for k,v in payload.items() if k!='files'})
        cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
        with (R/'reports'/('wire-'+stage+'-'+stamp+'.stdout')).open('xb') as out,(R/'reports'/('wire-'+stage+'-'+stamp+'.stderr')).open('xb') as err:
            child=subprocess.run(cmd,input=(json.dumps(payload)+'\n').encode(),stdout=out,stderr=err,timeout=limit)
        stdout=R/'reports'/('wire-'+stage+'-'+stamp+'.stdout');stderr=R/'reports'/('wire-'+stage+'-'+stamp+'.stderr')
        if child.returncode:raise RuntimeError('Remote stage nonzero '+str(child.returncode)+': '+stderr.read_text(encoding='utf-8',errors='replace')[-1800:])
        value=json.loads(stdout.read_text(encoding='utf-8'))
        if stage=='archive':
            folder=R/'originals';folder.mkdir();catalog=[]
            for row in value['files']:
                rel=pathlib.PurePosixPath(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
                data=base64.b64decode(row['data'],validate=True);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
                path=folder/str(rel);path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                assert sha(path)==row['sha256'];catalog.append({k:v for k,v in row.items() if k!='data'})
            assert catalog==value['final_census']
            value={k:v for k,v in value.items() if k!='files'};value['all_local_originals_independently_hashed']=True
        if stage=='probe':
            value['local_capacity']=payload['local_capacity']
            assert value['total_logical_bytes']+96*2**20<240*2**30
            assert value['physical_free_bytes']-96*2**20>=20*2**30
            assert value['host_memory']['MemAvailable']>=10*2**30
        filename={'CPU':'CPU-service-result','GPU':'GPU-service-result'}.get(stage,stage+'-result')+'.json'
        save(R/'reports'/filename,value)
        print(json.dumps({k:v for k,v in value.items() if k not in ['final_census']},ensure_ascii=False))
        if stage in ['CPU','GPU'] and (value['returncode']!=0 or value['final'].get('MainPID')!='0' or not value['independently_empty_original_cgroup']):raise RuntimeError('Required actual unit path failed; no automatic retry')
    except BaseException as e:
        save(R/'reports'/('FAILURE-'+stage+'-'+stamp+'.json'),{'type':type(e).__name__,'error':str(e),'scope_stops_no_retry':True});raise
    finally:
        save(R/'reports'/(kind+'-'+stage+'-'+stamp+'.json'),{'kind':kind,'seconds':time.monotonic()-began,'method':'Actual stage wall; SSH/startup/exit and failures included, zero wait exemption','science_credit':0,'remote_controller_sha256':hashlib.sha256(code.encode()).hexdigest()})
if __name__=='__main__':main()
