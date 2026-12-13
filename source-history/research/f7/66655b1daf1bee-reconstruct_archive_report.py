"""Local final-report correction only; all three original RPCs stay immutable."""
from common import *
from archive_protocol import plan,complete
def main():
    start=time.monotonic();folder=R/'reports/old-archive';jobs=[read(p) for p in sorted(folder.glob('rpc-*/result.json'))]
    assert len(jobs)==3 and all(j['status']=='PASS' and j['native_exitcode']==0 for j in jobs)
    initial,final=jobs[0]['census'],jobs[-1]['census'];assert initial==final
    shards=plan(initial);results=[j['shard'] for j in jobs if j['shard'] is not None]
    result=complete(initial,final,shards,results)
    # Derive exact raw-proof locations from received full-file objects and old
    # complete-file/code proofs; no data transfer or source job is repeated.
    from archive_link import old_index
    proofs=old_index()
    for p in (folder/'objects').glob('*.bin'):
        h=sha(p);assert h==p.stem;proofs[h]={'kind':'exact_retained_original_file','source':str(p),'bytes':p.stat().st_size}
    for row in result['files']:
        proof=proofs[row['sha256']];assert sha(proof['source'])==row['sha256'] and pathlib.Path(proof['source']).stat().st_size==row['bytes']
    save(folder/'VERIFIED_ORIGINALS.json',proofs);save(folder/'COMPLETE_ARCHIVE.json',result)
    save(R/'reports/LOCAL_ARCHIVE_REPORT_CORRECTION.json',{'status':'RECONSTRUCTED_FROM_ALL_UNCHANGED_NATIVE0_RPC_ORIGINALS_NO_RERUN','original_error':'complete() projected only path/bytes/identity, while the new stronger census also binds SHA and compressed-wire bound. Final report rejected after all3RPCs passed.',
       'fix':'Compare every exact field in the frozen per-shard census, including SHA/wire bound; do not omit new bindings.',
       'native_CPU_jobs_repeated':0,'network_calls':0,'GPU_started':False,'initial_final_census_exact':True,'all_complete_file_SHA_verified':True,
       'final_archive_sha256':sha(folder/'COMPLETE_ARCHIVE.json')})
    receipt('CPU','local-archive-report-reconstruction',start,method='Actual local exact report reconstruction from completed native0 operations; no server/GPU job rerun')
    print(json.dumps({'status':'OLD_FULL_ORIGINALS_COMPLETE','files':len(result['files']),'raw_bytes':sum(r['bytes'] for r in result['files']),'jobs_repeated':0}))
if __name__=='__main__':main()
