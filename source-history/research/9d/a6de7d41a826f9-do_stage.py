from common import *
import base64,os
def main():
    stage=sys.argv[1];assert stage in ['capacity','deploy','CPU','GPU']
    cap={'capacity':180,'deploy':45,'CPU':550,'GPU':1190}[stage]
    guard((cap if stage!='GPU' else 0)+1050)
    assert read(R/'reports/old-archive/COMPLETE_ARCHIVE.json')['census_exact']
    name=stage+'-'+stamp();folder=R/'reports'/name;folder.mkdir();start=time.monotonic();kind='GPU' if stage=='GPU' else 'CPU'
    payload={'stage':'probe' if stage=='capacity' else stage}
    try:
        if stage=='capacity':
            from local_capacity import local_capacity
            local=local_capacity()
        elif stage=='deploy':
            assert not (R/'reports/NEW_SOURCE.json').exists()
            payload['probe']=read(R/'reports/CAPACITY_READY.json')
            assert time.time()-payload['probe']['at_unix']<300
            case='monitor-v18-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:10]
            names=['SCOPE.json','STORAGE_FIXTURE.jsonl','window_sensor.py','sensor_reference.py','shared_gpu_policy.py','monitor_session.py','coverage_guard.py','bounded_diagnostics.py','admission.py','test_window.py','test_storage.py','test_archive.py','archive_link.py','archive_protocol.py','accepted_client.py','common.py','preflight.py','cpu_entry.py','gpu_entry.py','gpu_load.py']
            payload.update(case=case,files=[{'path':n,'bytes':(R/n).stat().st_size,'sha256':sha(R/n),'data':base64.b64encode((R/n).read_bytes()).decode()} for n in names])
            save(R/'reports/FROZEN_SOURCES.json',{n:sha(R/n) for n in names})
        else:
            spec=read(R/'reports/NEW_SOURCE.json');payload.update(case=spec['case'],manifest_sha256=spec['manifest_sha256'])
            for n,h in read(R/'reports/FROZEN_SOURCES.json').items():assert sha(R/n)==h
            if stage=='GPU':
                assert not (R/'reports/GPU-ATTEMPT.json').exists()
                cpu=read(R/'reports/CPU_SERVICE_RESULT.json');assert cpu['returncode']==0 and cpu['independently_empty_original_cgroup']
                assert cpu['preflight']['volume_admission']['status']=='PASS'
                assert len(list((R/'reports').glob('archive-rpc-*.json')))+4<=8
                save(R/'reports/GPU-ATTEMPT.json',{'attempt':1,'case':spec['case'],'whole_GPU_seconds_max':1200,'CPU_remaining_at_launch':3000-paid()['CPU'],'mandatory_CPU_archive_and_seal_reserved_seconds':1050,'started_unix':time.time(),'scope_sha256':sha(R/'SCOPE.json'),'no_retries_or_B4':True})
        save(folder/'request.json',{k:v for k,v in payload.items() if k!='files'})
        code=(R/'remote_control.py').read_text(encoding='utf-8')
        with (folder/'stdout').open('xb') as out,(folder/'stderr').open('xb') as err:
            q=subprocess.run([*SSH,'/usr/bin/python3','-B','-c',shlex.quote(code)],input=(json.dumps(payload)+'\n').encode(),stdout=out,stderr=err,timeout=cap)
        save(folder/'transport.json',{'returncode':q.returncode,'control_code_sha256':hashlib.sha256(code.encode()).hexdigest()})
        if q.returncode:raise RuntimeError('Stage transport failure '+str(q.returncode)+': '+(folder/'stderr').read_text(encoding='utf-8',errors='replace')[-1000:])
        value=json.loads((folder/'stdout').read_text(encoding='utf-8'))
        if stage=='capacity':
            assert value['total_logical_bytes']+96*2**20<240*2**30 and value['physical_free_bytes']-96*2**20>=20*2**30
            assert value['host_memory']['MemAvailable']>=10*2**30
            value['local_capacity']=local;save(R/'reports/CAPACITY_READY.json',value)
        elif stage=='deploy':save(R/'reports/NEW_SOURCE.json',{'case':value['case'],'manifest_sha256':value['manifest_sha256'],'version':18})
        else:
            save(R/'reports'/(stage+'_SERVICE_RESULT.json'),value)
            assert value['returncode']==0 and value['final']['MainPID']=='0' and value['independently_empty_original_cgroup'],'Actual required chain failed; no automatic new attempt'
        print(json.dumps(value))
    except BaseException as e:
        save(folder/'FAILURE.json',{'type':type(e).__name__,'error':str(e),'no_automatic_retry':True})
        if not (R/'reports/STOP_LOSS.json').exists():save(R/'reports/STOP_LOSS.json',{'status':'REQUIRED_STAGE_FAILED_NO_RETRY','stage':stage,'error':str(e),'GPU_attempt_started':(R/'reports/GPU-ATTEMPT.json').exists()})
        raise
    finally:receipt(kind,stage,start,method='Actual full controlled stage including local capacity work, SSH/startup/exit/failure; no wait exemption')
if __name__=='__main__':
    import sys
    main()
