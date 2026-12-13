"""Reuse independent original-XML replay, with a full-hash source resolver.
The audit does not import the candidate capture/metrics/session implementations.
"""
from common import *
import gzip,importlib.util,io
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
def audit(label,spec,passed=True):
    folder=R/'reports'/label;complete=read(folder/'COMPLETE_ARCHIVE.json');proofs=read(folder/'VERIFIED_ORIGINALS.json')
    files={row['path']:row for row in complete['files']}
    for row in files.values():
        p=pathlib.Path(proofs[row['sha256']]['source']);assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256']
    def obj(name):return Object(proofs[files[name]['sha256']]['source'])
    module=importlib.util.spec_from_file_location('old_independent_audit',OLD/'audit_originals.py');a=importlib.util.module_from_spec(module);module.loader.exec_module(a)
    cpu=json.loads(obj('result-CPU.json').read_text());gpu=json.loads(obj('result-GPU.json').read_text())
    for svc in [cpu,gpu]:assert svc['final']['MainPID']=='0' and svc['independently_empty_original_cgroup']
    pre=a.replay(View(files,proofs,'packet/preflight'),None)
    mon=a.replay(View(files,proofs,'packet/GPU-monitor'),gpu['unit'],True,passed)
    if passed:
        load=json.loads(obj('packet/gpu-load-result.json').read_text());assert load['status']=='PASS' and load['actual_load_seconds']>=900 and load['actual_kernel_iterations']>0
        assert load['optimizer_steps']==0 and not load['model_state_read_or_written'] and not load['scientific_training']
        assert cpu['returncode']==gpu['returncode']==0
        volume=json.loads(obj('packet/GPU-monitor/monitor-result.json').read_text())['diagnostic_volume']
        assert volume['decoded_bytes']<=256*2**20 and volume['physical_gzip_bytes']<=32*2**20 and volume['retained_RAM_bytes']<=2*2**20 and volume['queue_high_watermark']<=16
        summaries=[]
        for prefix,count in [('packet/reports/CPU-fault-injection-',20),('packet/reports/ARCHIVE_TESTS-',12),('packet/reports/CPU-storage-tests-',7)]:
            paths=[p for p in files if p.startswith(prefix) and p.endswith('.json')];assert len(paths)==1
            value=json.loads(obj(paths[0]).read_text());assert value['status']=='PASS' and value['tests']==count;summaries.append({'tests':count,'path':paths[0],'status':'PASS'})
    else:load=None;volume=None;assert cpu['returncode']==0 and gpu['returncode']==1
    result={'status':'PASS' if passed else 'OLD_FULL_ORIGINALS_COMPLETE_ORIGINAL_GPU_FAILURE_PRESERVED','files':len(files),'raw_bytes':sum(r['bytes'] for r in files.values()),
      'all_local_original_hashes_and_exact_final_census':True,'preflight_independent_trace':pre,'GPU_independent_trace':mon,
      'GPU_service_terminal':gpu,'load':load,'diagnostic_volume':volume,'old_results_not_reclassified':not passed,'science_credit':0,
      'Linux_test_summaries':summaries if passed else None,'independent_replay_source_sha256':sha(OLD/'audit_originals.py')}
    save(folder/'INDEPENDENT_AUDIT.json',result);print(json.dumps({k:v for k,v in result.items() if k!='GPU_service_terminal'}));return result
if __name__=='__main__':
    import sys
    start=time.monotonic();label=sys.argv[1]
    try:audit('old-archive' if label=='old' else 'new-archive',read(R/'reports'/('OLD_SOURCE.json' if label=='old' else 'NEW_SOURCE.json')),label!='old')
    finally:receipt('CPU','independent-'+label,start,method='Actual independent full original hashes and XML/query/mono-age/gap/strict99pct replay; no GPU work')
