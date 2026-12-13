"""Independent V20 raw XML/clock/identity replay, one decoded record at a time."""
import gzip,hashlib,io,json,xml.etree.ElementTree as ET
from pathlib import Path
from shared_gpu_policy import GPU
from ptcg_lab.archive_compressed import verify_archive

def original_bytes(proof):
    if proof['kind']=='original_full_hash_ACK':return verify_archive(proof['source'],proof['ACK'],collect=True)
    if proof['kind']=='exact_retained_original_file':return Path(proof['source']).read_bytes()
    raise ValueError('Unknown original byte proof')

def merged_length(ranges,began,ended):
    values=sorted((max(a,began),min(b,ended)) for a,b in ranges if a<ended and b>began);merged=[]
    for a,b in values:
        if b<=a:continue
        if merged and a<=merged[-1][1]:merged[-1][1]=max(b,merged[-1][1])
        else:merged.append([a,b])
    return sum(b-a for a,b in merged)

def replay_stream(result,stream,unit):
    samples=[];unknown=[];strict=[];pending=None;successful=None;expanded=0;queries=0;timeouts=0
    for line in stream:
        expanded+=len(line)
        if len(line)>2**20 or expanded>2*2**30 or not line.endswith(b'\n'):raise ValueError('Bounded complete decoded record')
        row=json.loads(line)
        if row['event']=='query':
            queries+=1
            assert row['end_mono']>=row['start_mono'] and abs(row['elapsed_seconds']-(row['end_mono']-row['start_mono']))<1e-6
            assert row['reaped'] and row['readers_joined'] and row['returncode'] is not None and not row['cleanup_errors']
            assert row['timeout_seconds']<=2 and row['attempt_index'] in [0,1]
            assert row['end_mono']<=row['deadline_mono'] and row['complete_information_end_mono']<=row['deadline_mono']
            assert len(row['stdout'].encode())<=256*2**10 and len(row['stderr'].encode())<=8192
            assert not row.get('output_limit_exceeded') and not row.get('stdout_truncated') and not row.get('stderr_truncated')
            if row['timed_out']:
                assert pending is None and row['attempt_index']==0 and row['parser_result']=='NOT_RUN';pending=row;timeouts+=1
            else:
                assert successful is None and row['returncode']==0 and not row.get('primary_error') and row['parser_result']==row['identity_result']=='PASS'
                assert row['attempt_index']==(1 if pending else 0)
                doc=ET.fromstring(row['stdout']);devices=doc.findall('gpu');assert doc.tag=='nvidia_smi_log' and len(devices)==1
                dev=devices[0]
                assert dev.findtext('uuid')==GPU['uuid'] and dev.findtext('product_name')==GPU['name'] and doc.findtext('driver_version')==GPU['driver']
                successful=row
        else:
            assert row['event']=='complete_inventory' and successful is not None
            s=row['sample'];q=successful;successful=None
            assert s['observed_mono']==q['start_mono'] and s['observed_unix']==q['start_unix'] and s['completed_mono']>=s['observed_mono']
            assert s['raw_xml_sha256']==hashlib.sha256(q['stdout'].encode()).hexdigest()
            assert s['supported'] and s['foreign_process_count']==0 and (s['SM'],s['memory'],s['framebuffer_MiB'])==(0,0,0)
            dev=ET.fromstring(q['stdout']).find('gpu');processes=dev.find('processes');assert processes is not None
            xmlp={int(p.findtext('pid')):p for p in processes}
            assert len(xmlp)==len(processes) and {p['pid'] for p in s['owned_processes']}==set(xmlp) and set(s['owned_identities'])==set(map(str,xmlp))
            total=0
            for pid,p in xmlp.items():
                identity=s['owned_identities'][str(pid)]
                assert unit and identity['uid']==1005 and identity['start_ticks']>0 and unit in identity['cgroup'].strip().split('/')
                assert p.findtext('type') in ['C','G','C+G','M','M+C']
                text=p.findtext('used_memory');assert text.endswith(' MiB');total+=int(text[:-4])
            assert total==s['owned_GPU_MiB']<=10240 and s['physical_free_MiB']>=20480
            if pending:
                assert s['fresh_resampling'];a=pending['start_mono'];b=s['completed_mono'];unknown.append((a,b));strict.append((samples[-1]['observed_mono'] if samples else a,b));pending=None
            else:assert not s['fresh_resampling']
            assert s==result['samples'][len(samples)]
            samples.append(s)
    assert successful is None and pending is None and samples==result['samples'] and queries==result['query_count']
    began=result['worker_began_mono'];ended=result['worker_ended_mono'];assert ended>began
    assert samples[0]['observed_mono']<=began and samples[-1]['observed_mono']>=ended
    gaps=[b['observed_mono']-a['observed_mono'] for a,b in zip(samples,samples[1:])];assert all(0<=g<=5 for g in gaps)
    unknown_seconds=merged_length(unknown,began,ended);coverage=1-unknown_seconds/(ended-began);strict_coverage=1-merged_length(strict,began,ended)/(ended-began)
    assert coverage>=.99 and strict_coverage>=.99 and abs(coverage-result['metrics']['coverage'])<1e-9 and abs(strict_coverage-result['stricter_metrics']['coverage'])<1e-9
    assert max(gaps,default=0)==result['metrics']['maximum_gap_seconds']
    assert result['status']=='PASS' and result['worker_returncode']==0 and result['all_query_children_reaped'] and not result['primary_error'] and not result['secondary_errors']
    return {'coverage':coverage,'stricter_coverage':strict_coverage,'maximum_gap_seconds':max(gaps,default=0),'unknown_seconds':unknown_seconds,'unknown_samples':len(unknown),'fallback_samples':timeouts,'queries':queries,'samples':len(samples),'decoded_bytes':expanded}

def verify_one(declared,verified,allow_CPU=False):
    if declared['CPU_readonly_fixture'] or not declared['GPU_work']:raise ValueError('Only actual GPU case in B performance measurement')
    raw=original_bytes(verified[declared['raw_trace_sha256']])
    if len(raw)>128*2**20 or len(raw)!=declared['raw_trace_bytes'] or hashlib.sha256(raw).hexdigest()!=declared['raw_trace_sha256']:raise ValueError('Original parsed monitor SHA/size')
    result=json.loads(raw);del raw
    sensor=original_bytes(verified[declared['raw_sensor_trace_sha256']])
    if len(sensor)>128*2**20 or len(sensor)!=declared['raw_sensor_bytes'] or hashlib.sha256(sensor).hexdigest()!=declared['raw_sensor_trace_sha256']:raise ValueError('Original gzip SHA/size')
    with gzip.GzipFile(fileobj=io.BytesIO(sensor),mode='rb') as stream:
        # readline bound also prevents an oversized malicious line allocation.
        def lines():
            while True:
                line=stream.readline(2**20+1)
                if not line:break
                yield line
        actual=replay_stream(result,lines(),declared['unit'])
    for key in ['coverage','stricter_coverage','maximum_gap_seconds','unknown_seconds','unknown_samples','fallback_samples','samples']:
        if actual[key]!=declared[key]:raise ValueError('Independent raw monitor mismatch: '+key)
    if declared['external_identity'] or declared['violations'] or not declared['complete']:raise ValueError('Foreign or incomplete original monitoring')
    return {**declared,'independently_streamed_and_XML_reparsed':True,'decoded_original_bytes':actual['decoded_bytes']}
