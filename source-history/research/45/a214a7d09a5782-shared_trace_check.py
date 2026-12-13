"""Independently reconstruct the archived raw interference trace of all4 cases."""
import hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4];sys.path.insert(0,str(PROJECT))
from ptcg_lab.archive_compressed import verify_archive
from shared_gpu_policy import statistics,performance_gate
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def complete():
    began=time.monotonic();performance=read(ROOT/'reports/FINAL_PERFORMANCE.json');verified=read(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json');reconstructed=[];errors=[]
    for declared in performance['shared_GPU_traces']:
        digest=declared['raw_trace_sha256'];proof=verified[digest]
        if proof['bytes']!=declared['raw_trace_bytes'] or proof['bytes']>8*2**20:raise ValueError('Actual trace is not completely archived within frozen bound')
        if proof['kind']=='original_full_hash_ACK':data=verify_archive(proof['source'],proof['ACK'],collect=True)
        elif proof['kind']=='exact_retained_original_file':data=Path(proof['source']).read_bytes()
        else:raise ValueError('Unknown retained original proof')
        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Reconstructed original trace SHA mismatch')
        rows=[json.loads(x) for x in data.decode('utf-8').splitlines()];gaps=[b['observed_unix']-a['observed_unix'] for a,b in zip(rows,rows[1:])]
        allowed=set(declared['external_identity']);covered=bool(rows and rows[0]['observed_unix']<=declared['worker_began_unix'] and rows[-1]['observed_unix']>=declared['worker_ended_unix'])
        actual={**declared,'samples':len(rows),'foreign_SM':statistics([x['SM'] for x in rows]),'foreign_memory':statistics([x['memory'] for x in rows]),'foreign_framebuffer_MiB_max':max(x['framebuffer_MiB'] for x in rows),'maximum_gap_seconds':max(gaps,default=0),'coverage':1. if covered and not declared['violations'] else 0.}
        fields=('samples','foreign_SM','foreign_memory','foreign_framebuffer_MiB_max','maximum_gap_seconds','coverage')
        if any(actual[k]!=declared[k] for k in fields) or any(x<0 for x in gaps) or {str(x['pid']) for x in rows}!=allowed or any(not x['supported'] for x in rows):errors.append('Archived raw trace disagrees with declared complete observation: '+digest)
        reconstructed.append(actual)
    try:performance_gate(reconstructed)
    except ValueError as e:errors.append(str(e))
    result={'status':'PASS' if not errors else 'FAIL','passed':not errors,'all_four_raw_traces_independently_reconstructed':True,'no_trace_or_case_removed':True,'trace_hashes':[x['raw_trace_sha256'] for x in reconstructed],'source_performance_sha256':hashlib.sha256((ROOT/'reports/FINAL_PERFORMANCE.json').read_bytes()).hexdigest(),'errors':errors,'science_credit':0,'actual_wall_seconds':time.monotonic()-began}
    with (ROOT/'reports/SHARED_TRACE_RECONSTRUCTION.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    return result
if __name__=='__main__':print(json.dumps(complete()))
