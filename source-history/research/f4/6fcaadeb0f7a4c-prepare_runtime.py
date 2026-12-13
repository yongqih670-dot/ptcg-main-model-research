from common import *
def main():
    # Original live GPU record is preserved as a storage-only CPU pressure fixture.
    path=OLD/'originals/packet/GPU-monitor/query-diagnostics.jsonl';rows=[json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
    q=max([r for r in rows if r['event']=='query'],key=lambda r:len(json.dumps(r)))
    (R/'STORAGE_FIXTURE.jsonl').write_text(json.dumps(q)+'\n',encoding='utf-8')
    tests=(OLD/'forward_candidate/test_storage.py').read_text(encoding='utf-8')
    tests=tests.replace("R/'originals/packet/GPU-monitor/query-diagnostics.jsonl'","C/'STORAGE_FIXTURE.jsonl'")
    tests=tests.replace("C/'reports'/(label+", "C/'reports'/(label+")
    (R/'test_storage.py').write_text(tests,encoding='utf-8')
    pre=(OLD/'preflight.py').read_text(encoding='utf-8').replace("out/'query-diagnostics.jsonl'","out/'query-diagnostics.jsonl.gz'")
    pre=pre.replace('from window_sensor import Audit,CaptureFailure,capture,metrics','from window_sensor import Audit,CaptureFailure,capture,metrics\nfrom admission import admit')
    pre=pre.replace("(out/'result.json').write_text", """if passed:
        import math
        measured=audit.maximum_query_record_bytes+audit.maximum_inventory_record_bytes+4096
        volume=admit(measured,900)
        observed_ratio=audit.physical_bytes/max(1,audit.bytes)
        physical_forecast=math.ceil(volume['GPU_decoded_forecast_with30pct_bytes']*min(1.05,observed_ratio*1.3))
        if physical_forecast>audit.physical_limit:passed=False;result['status']='ENVIRONMENT_NOT_READY';result['primary_error']='Measured gzip physical forecast plus30pct exceeds quota; no GPU start'
        result['volume_admission']={**volume,'status':'PASS' if passed else 'FAIL','measured_query_plus_inventory_bytes_with_GPU_birth_allowance':measured,'measured_preflight_decoded_bytes':audit.bytes,'measured_preflight_physical_bytes':audit.physical_bytes,'observed_gzip_ratio':observed_ratio,'GPU_physical_forecast_bytes_with_margin':physical_forecast}
    (out/'result.json').write_text""")
    (R/'preflight.py').write_text(pre,encoding='utf-8')
    session=(R/'monitor_session.py').read_text(encoding='utf-8')
    session=session.replace("'no_B4_or_PPO_or_science':True", "'diagnostic_volume':{'decoded_bytes':audit.bytes,'physical_gzip_bytes':audit.physical_bytes,'retained_RAM_bytes':audit.retained_bytes,'queue_high_watermark':audit.queue_high_watermark,'maximum_query_record_bytes':audit.maximum_query_record_bytes,'maximum_inventory_record_bytes':audit.maximum_inventory_record_bytes},'no_B4_or_PPO_or_science':True")
    (R/'monitor_session.py').write_text(session,encoding='utf-8')
    for name in ['gpu_entry.py','gpu_load.py']:(R/name).write_bytes((OLD/name).read_bytes())
    code=(OLD/'remote_control.py').read_text(encoding='utf-8').replace('monitor-v17-','monitor-v18-').replace('ptcg-monitor-v17-','ptcg-monitor-v18-')
    code=code.replace("or name=='SCOPE.json'","or name in ['SCOPE.json','STORAGE_FIXTURE.jsonl']")
    code=code.replace("'archive':120", "'archive':120") # Old aggregate role is removed below.
    start=code.index("        else:\n            assert case.resolve()")
    end=code.index("    print(json.dumps(result",start)
    code=code[:start]+"        else:raise ValueError('Only probe/deploy/CPU/GPU; archival must use bounded streaming CPU RPC')\n"+code[end:]
    code=code.replace("{'probe':150,'deploy':30,'CPU':530,'GPU':1150,'archive':120}","{'probe':150,'deploy':30,'CPU':530,'GPU':1150}")
    code=code.replace("assert pre['metrics']['coverage']>=.99 and pre['metrics']['maximum_gap_seconds']<=5","assert pre['metrics']['coverage']>=.99 and pre['metrics']['maximum_gap_seconds']<=5\n        assert pre['volume_admission']['status']=='PASS'\n        assert pre['volume_admission']['GPU_decoded_forecast_with30pct_bytes']<=256*2**20 and pre['volume_admission']['GPU_physical_forecast_bytes_with_margin']<=32*2**20")
    (R/'remote_control.py').write_text(code,encoding='utf-8')
    (R/'cpu_entry.py').write_text("""import pathlib,subprocess,sys
R=pathlib.Path(__file__).resolve().parent
def main():
    for name in ['test_window.py','test_archive.py','test_storage.py']:
        with (R/(name+'.stdout')).open('xb') as out,(R/(name+'.stderr')).open('xb') as err:
            q=subprocess.run([sys.executable,'-I','-B',str(R/name)],stdout=out,stderr=err,timeout=90)
        if q.returncode:raise SystemExit(q.returncode)
    raise SystemExit(subprocess.run([sys.executable,'-I','-B',str(R/'preflight.py')],timeout=380).returncode)
if __name__=='__main__':main()
""",encoding='utf-8')
    # Adopt only the already tested Windows extended-path capacity scanner.
    old=(OLD/'run_phase.py').read_text(encoding='utf-8');begin=old.index('def local_capacity():');end=old.index('def main():',begin)
    (R/'local_capacity.py').write_text('import ctypes,os,pathlib,shutil\nfrom common import P\n'+old[begin:end],encoding='utf-8')
    print(json.dumps({'runtime_prepared':True,'old_archive_complete':read(R/'reports/old-archive/COMPLETE_ARCHIVE.json')['census_exact'],'scope_CPU_paid':paid()['CPU']}))
if __name__=='__main__':main()
