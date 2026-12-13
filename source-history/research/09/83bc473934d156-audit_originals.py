"""Independent offline replay of original command records, clocks and census.

Does not import the candidate capture(), metrics() or session verdict functions.
"""
import hashlib,json,pathlib,time,xml.etree.ElementTree as ET
R=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def replay(folder,unit,gpu=False,require_pass=True):
    result=read(folder/('monitor-result.json' if gpu else 'result.json'))
    events=[json.loads(s) for s in (folder/'query-diagnostics.jsonl').read_text(encoding='utf-8').splitlines()]
    queries=[r for r in events if r['event']=='query'];samples=[];unknown=[];pending=[];last_start=None
    for row in events:
        if row['event']=='query':
            assert row['end_mono']>=row['start_mono'] and abs(row['elapsed_seconds']-(row['end_mono']-row['start_mono']))<1e-6
            assert row['reaped'] and row['readers_joined'] and row['returncode'] is not None
            assert row['timeout_seconds']<=2 and row['attempt_index'] in [0,1]
            assert row['end_mono']<=row['deadline_mono'] and row['complete_information_end_mono']<=row['deadline_mono']
            assert len(row['stdout'].encode())<=256*2**10 and len(row['stderr'].encode())<=8192
            if row['timed_out']:
                assert row['parser_result']=='NOT_RUN';pending.append(row)
            else:
                assert row['returncode']==0 and not row.get('primary_error') and row['parser_result']==row['identity_result']=='PASS'
                assert not row['cleanup_errors'] and not row.get('output_limit_exceeded')
                doc=ET.fromstring(row['stdout']);devices=doc.findall('gpu');assert doc.tag=='nvidia_smi_log' and len(devices)==1
                dev=devices[0];assert dev.findtext('uuid')=='GPU-00000000-0000-0000-0000-12b9377cbe7e'
                assert doc.findtext('driver_version')=='615.71.09' and dev.findtext('product_name')=='NVIDIA GeForce RTX 4090 D'
                last_start=row['start_mono']
        else:
            assert row['event']=='complete_inventory';s=row['sample'];assert s['observed_mono']==last_start
            assert s['completed_mono']>=s['observed_mono']
            successful=[q for q in queries if q['start_mono']==s['observed_mono']]
            assert len(successful)==1;q=successful[0]
            assert s['raw_xml_sha256']==hashlib.sha256(q['stdout'].encode()).hexdigest()
            assert s['observed_unix']==q['start_unix'] # Never refresh old measurement time.
            assert s['supported'] and s['foreign_process_count']==0 and (s['SM'],s['memory'],s['framebuffer_MiB'])==(0,0,0)
            dev=ET.fromstring(q['stdout']).find('gpu');rows=dev.find('processes');assert rows is not None
            xmlp={int(p.findtext('pid')):p for p in rows}
            assert {p['pid'] for p in s['owned_processes']}==set(xmlp)
            assert set(s['owned_identities'])==set(map(str,xmlp))
            for pid,p in xmlp.items():
                identity=s['owned_identities'][str(pid)]
                assert unit and identity['uid']==1005 and identity['start_ticks']>0 and unit in identity['cgroup'].strip().split('/')
                assert p.findtext('type') in ['C','G','C+G','M','M+C']
            assert s['owned_GPU_MiB']<=10240 and s['physical_free_MiB']>=20480
            if pending:
                assert len(pending)==1 and s['fresh_resampling']
                unknown.append([pending[0]['start_mono'],s['completed_mono']]);pending=[]
            else:assert not s['fresh_resampling']
            samples.append(s)
    assert not pending
    if require_pass:assert result['status']=='PASS'
    assert result['samples']==samples
    began=result['worker_began_mono'] if gpu else samples[0]['observed_mono']
    ended=result['worker_ended_mono'] if gpu else samples[-1]['observed_mono']
    assert ended>began
    bracketed=samples[0]['observed_mono']<=began and samples[-1]['observed_mono']>=ended
    if require_pass:assert bracketed
    gaps=[b['observed_mono']-a['observed_mono'] for a,b in zip(samples,samples[1:])]
    assert all(0<=v<=5 for v in gaps)
    # Reconstruct uncertainty solely from original timeout query attempts and the
    # NEXT actual complete inventory. Do not trust the candidate's interval list.
    clipped=sorted([max(began,a),min(ended,b)] for a,b in unknown if a<ended and b>began)
    merged=[]
    for a,b in clipped:
        if merged and a<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],b)
        else:merged.append([a,b])
    uncertainty=sum(b-a for a,b in merged);coverage=(1-uncertainty/(ended-began)) if bracketed else 0.
    # Also compute a stricter bound back to the prior valid measurement for every
    # failed query. Both bounds must pass99%; no optimistic uncertainty is hidden.
    strict=[]
    for a,b in unknown:
        prior=[s['observed_mono'] for s in samples if s['observed_mono']<=a]
        strict.append([max(began,max(prior) if prior else began),min(ended,b)])
    strict.sort();strict_merged=[]
    for a,b in strict:
        if b<=a:continue
        if strict_merged and a<=strict_merged[-1][1]:strict_merged[-1][1]=max(strict_merged[-1][1],b)
        else:strict_merged.append([a,b])
    strict_coverage=(1-sum(b-a for a,b in strict_merged)/(ended-began)) if bracketed else 0.
    if require_pass:assert coverage>=.99 and strict_coverage>=.99
    assert abs(coverage-result['metrics']['coverage'])<1e-9
    assert abs(max(gaps)-result['metrics']['maximum_gap_seconds'])<1e-9
    if gpu and require_pass:assert result['worker_returncode']==0 and result['all_query_children_reaped'] and not result['primary_error'] and not result['secondary_errors']
    return {'status':'PASS' if require_pass else 'PARTIAL_ORIGINALS_VERIFIED_NOT_ACCEPTED','query_count':len(queries),'complete_inventories':len(samples),'timeout_queries':sum(q['timed_out'] for q in queries),
       'coverage':coverage,'stricter_previous_measurement_uncertainty_coverage':strict_coverage,'unknown_seconds':uncertainty,
       'maximum_gap_seconds':max(gaps),'maximum_complete_observation_age_seconds':max(s['completed_mono']-s['observed_mono'] for s in samples),
       'maximum_query_elapsed_seconds':max(q['elapsed_seconds'] for q in queries),
       'maximum_owned_GPU_MiB':max(s['owned_GPU_MiB'] for s in samples),'bracketed_worker_start_and_exit':bracketed,
       'original_diagnostics_sha256':sha(folder/'query-diagnostics.jsonl'),'independent_XML_and_timestamp_and_identity_replay':True}
def main():
    began=time.monotonic();O=R/'originals'
    if not (R/'reports/archive-result.json').exists():
        partial=read(R/'reports/PARTIAL_ORIGINAL_RECOVERY.json');catalog=partial['files']
        for row in catalog:assert (O/row['path']).stat().st_size==row['bytes'] and sha(O/row['path'])==row['sha256']
        manifest=read(O/'manifest.json');frozen=read(R/'reports/FROZEN_SOURCES.json')
        assert {r['path']:r['sha256'] for r in manifest}==frozen
        for name,h in frozen.items():assert sha(R/name)==h
        linux=json.loads((O/'packet/linux-tests.stdout').read_text(encoding='utf-8').strip())
        assert linux['status']=='PASS' and linux['tests']==20 and linux['real_direct_children']
        cpu=read(R/'reports/CPU-service-result.json');gpu_service=read(R/'reports/GPU-service-result.json')
        for service in [cpu,gpu_service]:assert service['final']['MainPID']=='0' and service['independently_empty_original_cgroup']
        assert cpu['returncode']==0 and gpu_service['returncode']==1
        stop=read(O/'PREEMPTIVE_RESOURCE_STOP.json');assert stop['only_owned_GPU_load_child'] and not stop['GPU_validation_pass']
        gpu=replay(O/'packet/GPU-monitor',gpu_service['unit'],True,False)
        report={'status':'FAIL_REAL_DIAGNOSTIC_CAPACITY_STOP_AND_LOCAL_ARCHIVE_INCOMPLETE','complete_local_objects_verified':len(catalog),
          'complete_local_object_bytes':sum(r['bytes'] for r in catalog),'GPU_raw_original_diagnostics_independently_replayed':gpu,
          'Linux_real_process_tests':linux,'CPU_300_inventory_admission_service_returncode':cpu['returncode'],
          'CPU_preflight_full_raw_trace_locally_available':False,'CPU_preflight_independent_full_trace_audit':'NOT_COMPLETED: raw trace remains on server; no invented coverage statistics',
          'full_original_namespace_locally_complete':False,'final_server_census_locally_received':False,
          'transport_failures_retained':True,'all_GPU_attempts':1,'no_second_GPU_or_B4':True,
          'original_GPU_terminal':gpu_service,'CPU_terminal':cpu,'resource_stop':stop,
          'underlying_V16_driver_or_host_timeout_cause':'UNCONFIRMED; failed query original diagnostic absent',
          'this_GPU_observed_query_timeouts':gpu['timeout_queries'],'this_GPU_failure_cause':'Controller-preempted at diagnostic byte-forecast risk; frozen900second load not completed. Not a recurrence proof or rejection of the V16 driver hypothesis.',
          'science_credit':0,'formal_enablement':False,'no_active_job':True}
        (R/'reports/INDEPENDENT_ACCEPTANCE.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        (R/'reports/CPU-independent-audit.json').write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-began,'method':'Actual partial complete-object full hashes, independent XML/query/mono-age/gap/coverage replay; missing census and full preflight explicitly not accepted'}),encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k not in ['original_GPU_terminal','CPU_terminal','resource_stop']}));return
    catalog=read(R/'reports/archive-result.json')['final_census']
    for row in catalog:assert (O/row['path']).stat().st_size==row['bytes'] and sha(O/row['path'])==row['sha256']
    manifest=read(O/'manifest.json')
    for row in manifest:assert sha(O/'packet'/row['path'])==row['sha256']
    tests=list((O/'packet/reports').glob('CPU-fault-injection-*.json'));assert len(tests)==1
    suite=read(tests[0]);assert suite['status']=='PASS' and suite['tests']==20 and suite['real_direct_children']
    cpu=read(O/'result-CPU.json');assert cpu['returncode']==0 and cpu['final']['MainPID']=='0' and cpu['independently_empty_original_cgroup']
    preflight=replay(O/'packet/preflight',None)
    report={'status':'CPU_ONLY_READY','all_originals_full_hash_and_final_census_verified':True,'files':len(catalog),'bytes':sum(r['bytes'] for r in catalog),'Linux_real_process_tests':suite,'preflight':preflight,'science_credit':0}
    if (O/'result-GPU.json').exists():
        unit=read(O/'ticket-GPU.json')['unit'];service=read(O/'result-GPU.json')
        assert service['final']['MainPID']=='0' and service['independently_empty_original_cgroup']
        if service['returncode']!=0:
            stop=read(O/'PREEMPTIVE_RESOURCE_STOP.json');assert stop['only_owned_GPU_load_child'] and not stop['GPU_validation_pass']
            gpu=replay(O/'packet/GPU-monitor',unit,True,False)
            report.update(status='FAIL_REAL_VALIDATION_PREEMPTIVE_DIAGNOSTIC_CAPACITY_STOP',GPU=gpu,original_GPU_terminal=service,
              stop_receipt=stop,real_validation_not_retried=True,full900second_load_not_completed=True,
              no_full_GPU_numeric_or_PPO_or_cold_evidence_claimed=True)
        else:
            gpu=replay(O/'packet/GPU-monitor',unit,True);load=read(O/'packet/gpu-load-result.json')
            assert load['status']=='PASS' and load['actual_load_seconds']>=900 and load['actual_kernel_iterations']>0
            assert load['optimizer_steps']==0 and not load['scientific_training'] and not load['model_state_read_or_written']
            assert load['peak_GPU_allocated_bytes']<10*2**30
            report.update(status='PASS_COMPONENT_ONLY',GPU=gpu,isolated_load=load,original_GPU_terminal=service)
    (R/'reports/INDEPENDENT_ACCEPTANCE.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (R/'reports/CPU-independent-audit.json').write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-began,'method':'Actual independent local full census/hash and XML/clock/coverage replay, no model/GPU execution'}),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ['original_GPU_terminal','Linux_real_process_tests']}))
if __name__=='__main__':main()
