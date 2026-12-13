"""Small non-adopted opaque wire proposals; no tensors or GPU operations."""
import gc,hashlib,json,pathlib,sys,time,zlib
import numpy as np
import psutil

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PROJECT=ROOT.parents[4]

def lane4(raw,inverse=False):
    n=len(raw)//4*4
    shape=(4,-1) if inverse else (-1,4)
    return np.frombuffer(raw[:n],dtype=np.uint8).reshape(shape).T.copy().tobytes()+raw[n:]

def bit32(raw,inverse=False):
    n=len(raw)//32*32
    if not n:return raw
    data=np.frombuffer(raw[:n],dtype=np.uint8)
    if inverse:
        bits=np.unpackbits(data,bitorder='little').reshape(32,-1).T.copy().reshape(-1)
    else:
        bits=np.unpackbits(data.reshape(-1,4),axis=1,bitorder='little').T.copy().reshape(-1)
    return np.packbits(bits,bitorder='little').tobytes()+raw[n:]

def main():
    started=time.monotonic();proc=psutil.Process();proc.cpu_affinity([proc.cpu_affinity()[0]])
    minimum=psutil.virtual_memory().available;peak=0
    def guard():
        nonlocal minimum,peak
        minimum=min(minimum,psutil.virtual_memory().available);peak=max(peak,proc.memory_info().rss)
        if minimum<8*2**30 or peak>512*2**20 or time.monotonic()-started>120:raise RuntimeError('Small local proposal envelope')
    try:
        guard()
        if minimum<8*2**30+384*2**20:raise MemoryError('Local reserve plus small-proposal margin')
        registration=json.loads((HERE/'REGISTER_BITPLANE.json').read_text(encoding='utf-8'))
        if hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()!=registration['source_sha256']:raise ValueError('Preregistered proposal code differs')
        sys.path.insert(0,str(PROJECT));from ptcg_lab.archive_compressed import verify_archive
        folder=ROOT/'reports'/('job-'+registration['closed_wire_case'])
        acks=[json.loads(x) for x in (folder/'actual-archive-ACKs.jsonl').read_text(encoding='utf-8').splitlines()]
        models=[]
        for digest in registration['original_model_sha256']:
            ack=next(x for x in acks if x['sha256']==digest)
            data=verify_archive(folder/'full-archive',ack,collect=True)
            if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Full original SHA mismatch')
            models.append(data);guard()
        a,b=models
        if len(a)!=len(b):raise ValueError('Same-size original evidence required')
        samples=[];width=2**20
        for i in range(4):
            guard();offset=((len(a)-width)*i//3//65536)*65536
            prior=a[offset:offset+width];raw=b[offset:offset+width]
            delta=np.bitwise_xor(np.frombuffer(prior,dtype=np.uint8),np.frombuffer(raw,dtype=np.uint8)).tobytes()
            values={'current_xor_zlib1':len(zlib.compress(delta,1))}
            for name,transform,level in [('byte_lane4_zlib6',lane4,6),('bit_lane32_zlib1',bit32,1),('bit_lane32_zlib6',bit32,6)]:
                t=time.monotonic();packed=zlib.compress(transform(delta),level);restored=transform(zlib.decompress(packed),True)
                reconstructed=np.bitwise_xor(np.frombuffer(restored,dtype=np.uint8),np.frombuffer(prior,dtype=np.uint8)).tobytes()
                if restored!=delta or reconstructed!=raw:raise ValueError('Original bytes not exact')
                values[name]={'bytes':len(packed),'sample_transform_compress_roundtrip_seconds':time.monotonic()-t,'original_SHA_exact':hashlib.sha256(reconstructed).hexdigest()==hashlib.sha256(raw).hexdigest()}
            samples.append({'offset':offset,'raw_bytes':width,**values})
        for count in (0,1,3,4,17,31,32,35,65539):
            raw=bytes((i*37+11)%256 for i in range(count))
            for transform in (lane4,bit32):
                if transform(transform(raw),True)!=raw:raise ValueError('Arbitrary-length inverse failed')
        guard();base=sum(x['current_xor_zlib1'] for x in samples)
        totals={name:sum(x[name]['bytes'] for x in samples) for name in ('byte_lane4_zlib6','bit_lane32_zlib1','bit_lane32_zlib6')}
        result={'status':'BOUNDED_SAMPLE_ONLY','runtime_adopted':False,'source_sha256':registration['source_sha256'],'original_full_file_SHA_verified':registration['original_model_sha256'],'samples':samples,'current_sample_encoded_bytes':base,'variant_sample_encoded_bytes':totals,'variant_sample_reductions':{k:1-v/base for k,v in totals.items()},'arbitrary_length_roundtrips':18,'peak_RSS_bytes':peak,'minimum_host_available_bytes':minimum,'actual_wall_seconds':time.monotonic()-started,'whole_file_wire_GPU_and_performance_acceptance_not_done':True,'science_credit':0,'active_runtime_policy_protocol_changes':False}
        with (HERE/'BITPLANE_SAMPLE_RESULT.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
        print(json.dumps({k:v for k,v in result.items() if k!='samples'}))
    finally:
        with (ROOT/'reports/preparation-bitplane-sample.json').open('x',encoding='utf-8') as f:json.dump({'aggregation_id':'framework-v4-bitplane-sample','kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual small local non-adopted opaque-byte proposal including full original gzip SHA, fixed4MiB sample, inverse checks; no GPU/science.','science_credit':0},f,indent=2)

if __name__=='__main__':main()
