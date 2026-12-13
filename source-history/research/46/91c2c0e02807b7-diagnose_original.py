"""Offline original V16 frames only; no invented timeout diagnostics."""
import gzip,hashlib,json,pathlib,time
R=pathlib.Path(__file__).resolve().parent;V=R.parent/'v16_20261108_B4_forward'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def main():
    began=time.monotonic();cat=read(V/'reports/case-0/COMPLETE_ORIGINAL_CATALOG.json')['files'];proofs=read(V/'reports/case-0/VERIFIED_ORIGINALS.json')
    selected=[r for r in cat if r['path'].endswith('/idle-gpu-raw.jsonl.gz')]
    assert len(selected)==1;row=selected[0]
    if row['sha256'] in proofs:
        proof=proofs[row['sha256']];assert proof['kind']=='exact_retained_original_file';path=pathlib.Path(proof['source'])
    else:
        paths=list((V/'reports/case-0').rglob(row['sha256']+'.bin'))
        if not paths:paths=list((V/'reports/case-0').rglob('*'+row['sha256']+'*'))
        assert len(paths)==1,paths;path=paths[0]
    data=path.read_bytes();assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
    frames=[json.loads(line) for line in gzip.decompress(data).splitlines()]
    ages=sorted(f['observed_unix']-f['capture_started_unix'] for f in frames)
    gaps=[b['observed_unix']-a['observed_unix'] for a,b in zip(frames,frames[1:])]
    report={'status':'ORIGINAL_VALID_FRAMES_ONLY','frames':len(frames),'raw_original_sha256':row['sha256'],'source_path':str(path),
       'observed_valid_capture_latency_seconds':{'minimum':min(ages),'median':ages[len(ages)//2],'p95':ages[int(.95*len(ages))],'maximum':max(ages)},
       'maximum_valid_frame_gap_seconds':max(gaps),
       'confirmed_cause':'The required nvidia-smi subcommand exceeded its original2second limit. Its TimeoutExpired escaped capture before raw diagnostic retention, invalidating required monitoring.',
       'unknown':'No retained partial stdout/stderr/start-end monotonic data for THAT timed-out command. Driver, GPU, scheduler, host IO or IPC underlying cause cannot be distinguished. Completed-frame latencies do not reconstruct the failed query.',
       'hypothesis_under_test':'One occasional query timeout may be recoverable through ONE genuinely fresh inventory within the unchanged previous-observation5second window. Real diagnostic is finite evidence only.',
       'V16_still_invalid':True,'old_coverage_not_revised':0.0,'old_monitoring_freshness_or_thresholds_not_relaxed':True}
    (R/'reports/ORIGINAL_CAUSE_REVIEW.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (R/'reports/CPU-original-diagnosis.json').write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-began,'method':'Actual offline original gzip/hash/frame diagnosis; no server or GPU work'}),encoding='utf-8')
    print(json.dumps(report))
if __name__=='__main__':main()
