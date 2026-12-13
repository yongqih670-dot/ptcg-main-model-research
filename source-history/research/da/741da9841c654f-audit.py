from common import *
import gzip,xml.etree.ElementTree as ET
from replay_impl import Object,View,replay
def main():
    guard(180);started=time.monotonic()
    try:
        archive=read(R/'reports/COMPLETE_ARCHIVE.json');proofs=read(R/'reports/VERIFIED_ORIGINALS.json');files={r['path']:r for r in archive['files']}
        assert len(files)==62 and sum(r['bytes'] for r in files.values())==20658023 and archive['census_exact']
        for row in files.values():
            p=pathlib.Path(proofs[row['sha256']]['source']);assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256']
        def obj(name):return Object(proofs[files[name]['sha256']]['source'])
        def value(name):return json.loads(obj(name).read_text())
        manifest=value('manifest.json');assert {r['path']:r['sha256'] for r in manifest}==read(ORIGINAL/'reports/FROZEN_SOURCES.json')
        gpu=value('result-GPU.json');cpu=value('result-CPU.json');ticket=value('ticket-GPU.json')
        for svc in [gpu,cpu]:assert svc['returncode']==0 and svc['final']['MainPID']=='0' and svc['independently_empty_original_cgroup']
        unit=ticket['unit'];assert unit=='ptcg-monitor-v18-15ed1c65ab-gpu.service'
        pre=replay(View(files,proofs,'packet/preflight'),None)
        actual=replay(View(files,proofs,'packet/GPU-monitor'),unit,True)
        assert pre['query_count']==300 and actual['query_count']==898 and actual['complete_inventories']==898
        assert actual['coverage']>=.99 and actual['stricter_previous_measurement_uncertainty_coverage']>=.99 and actual['maximum_gap_seconds']<=5
        result=value('packet/GPU-monitor/monitor-result.json');volume=result['diagnostic_volume'];load=value('packet/gpu-load-result.json')
        assert load['status']=='PASS' and load['actual_load_seconds']>=900 and load['actual_kernel_iterations']==112478 and load['sample_repeat_abs_error']==0
        assert load['optimizer_steps']==0 and not load['scientific_training'] and not load['model_state_read_or_written']
        assert volume['retained_RAM_bytes']<=2*2**20 and volume['queue_high_watermark']<=16
        trace=pathlib.Path(proofs[files['packet/GPU-monitor/query-diagnostics.jsonl.gz']['sha256']]['source'])
        assert trace.stat().st_size==volume['physical_gzip_bytes']<=32*2**20
        decoded=queries=inventory=0;last_query=None
        with gzip.open(trace,'rb') as stream:
            for line in stream:
                decoded+=len(line);assert decoded<=256*2**20;row=json.loads(line)
                if row['event']=='query':
                    queries+=1;last_query=row
                    assert not row['timed_out'] and row['returncode']==0 and not row['stdout_truncated'] and not row['stderr_truncated']
                    assert row['reaped'] and row['readers_joined']
                else:
                    inventory+=1;s=row['sample'];device=ET.fromstring(last_query['stdout']).find('gpu');processes=device.find('processes');assert processes is not None
                    owned=[]
                    for p in processes:
                        assert p.tag=='process_info';m=p.findtext('used_memory').split();assert len(m)==2 and m[1]=='MiB' and m[0].isdigit()
                        owned.append({'pid':int(p.findtext('pid')),'type':p.findtext('type'),'framebuffer_MiB':int(m[0])})
                    assert owned==s['owned_processes'] and sum(p['framebuffer_MiB'] for p in owned)==s['owned_GPU_MiB']
                    assert s['foreign_process_count']==0 and (s['SM'],s['memory'],s['framebuffer_MiB'])==(0,0,0)
        assert decoded==volume['decoded_bytes']==67077528 and queries==inventory==898
        tests=[]
        for prefix,count in [('packet/reports/CPU-fault-injection-',20),('packet/reports/ARCHIVE_TESTS-',12),('packet/reports/CPU-storage-tests-',7)]:
            paths=[n for n in files if n.startswith(prefix) and n.endswith('.json')];assert len(paths)==1
            v=value(paths[0]);assert v['status']=='PASS' and v['tests']==count;tests.append({'tests':count,'status':'PASS','original_file':paths[0]})
        session=read(R/'reports/AUTHENTICATED_SESSION_PASS.json');assert session['same_SSH_process'] and session['session_result']['returncode']==0
        assert len(set(session['all_peer_PIDs']))==1 and session['requests']==5
        report={'status':'PASS_ORIGINAL_V18_FULL_ARCHIVE_AND_INDEPENDENT_898_FRAME_REPLAY','files':62,'raw_bytes':20658023,'all_local_full_original_SHA_and_exact_initial_final_census':True,
          'GPU_independent_replay':actual,'preflight_independent_replay':pre,'diagnostic_volume_verified':volume,
          'XML_process_inventory_and_memory_sums_independently_rederived':True,'gzip_CRC_full_decoded_length_and_physical_bytes_verified':True,
          'original_Linux_tests':tests,'load':load,'GPU_original_unit':unit,'GPU_original_invocation_ID':gpu['initial']['InvocationID'],
          'GPU_original_native_exit':0,'GPU_original_cgroup_empty':True,'GPU_original_receipt_sha256':sha(ORIGINAL/'reports/GPU_SERVICE_RESULT.json'),
          'one_authenticated_connection':True,'serial_business_requests':5,'session_native_exit':0,'session_peer_PID':session['all_peer_PIDs'][0],
          'new_GPU_or_sampling_or_science_work':0,'candidate_capture_metrics_or_session_code_used_for_replay':False}
        save(R/'reports/INDEPENDENT_ACCEPTANCE.json',report)
        print(json.dumps({k:v for k,v in report.items() if k not in ['original_Linux_tests','load']}))
    finally:charge('independent-audit',time.monotonic()-started,'Actual local full62original hashes, gzipCRC/decoded volume, independent898XML/identity/monotonic/bracket/5s/99pct replay; no GPU work')
if __name__=='__main__':main()
