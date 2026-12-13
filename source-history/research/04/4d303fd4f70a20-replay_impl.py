import hashlib,json,pathlib,gzip,io,xml.etree.ElementTree as ET
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Object:
    def __init__(self,path,compressed=False):self.path=pathlib.Path(path);self.compressed=compressed
    def read_text(self,encoding='utf-8'):
        raw=self.path.read_bytes()
        if self.compressed:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:raw=stream.read(256*2**20+1)
            assert len(raw)<=256*2**20,'Independent decoded diagnostic envelope exceeded'
        return raw.decode(encoding)
    def read_bytes(self):return self.path.read_bytes()

class View:
    def __init__(self,files,proofs,prefix):self.files=files;self.proofs=proofs;self.prefix=prefix
    def __truediv__(self,name):
        path=self.prefix+'/'+name;compressed=False
        if path not in self.files and name=='query-diagnostics.jsonl':path+='.gz';compressed=True
        row=self.files[path];return Object(self.proofs[row['sha256']]['source'],compressed)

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
