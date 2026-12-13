"""Report historical durable-checkpoint timing proxies without altering training."""
import sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def main():
    start=time.monotonic();s=read_json(ROOT/'research/autonomy/state.json');ref=s['forward_phases']['TR12']['early_stop_recovery']
    assert sha256(ROOT/ref['path'])==ref['sha256'];m=read_json(ROOT/ref['path']);raw=ROOT/m['recovery_source_root']
    rows=[]
    for path in (raw/'archive-outbox').glob('*.json'):
        row=read_json(path)
        if row['object'].startswith('checkpoint-commits/objects/cp-'):
            rows.append({'sequence':row['sequence'],'object':row['object'],'sha256':row['sha256'],
                'file_mtime_ns':row['file_identity'][3],
                'outbox_evidence':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}})
    rows.sort(key=lambda r:r['file_mtime_ns'])
    gaps=[{'from_sequence':a['sequence'],'to_sequence':b['sequence'],
           'file_mtime_gap_seconds':(b['file_mtime_ns']-a['file_mtime_ns'])/1e9} for a,b in zip(rows,rows[1:])]
    out=ROOT/'research/autonomy/TR12-checkpoint-cadence-audit.json';assert not out.exists()
    report={'at':utcnow(),'source_run_id':m['source_run_id'],'checkpoint_objects':rows,'gaps':gaps,
        'configured_trigger_seconds':600,'maximum_file_mtime_gap_seconds':max(x['file_mtime_gap_seconds'] for x in gaps),
        'file_mtime_gaps_over600':sum(x['file_mtime_gap_seconds']>600 for x in gaps),
        'strict600_second_durable_publication_compliance_certified':False,
        'evidence_limit':'File mtimes are wall-clock proxies for immutable-object writes, not exact monotonic commit completion times. They do not certify600s durable publication.',
        'source_code_mechanism':'The trigger is checked after complete BO3 work; last_cp is reset after save finishes. Save/hash/I/O and archive barriers add elapsed time. Configuration600 alone is not a hard durable-publication guarantee.',
        'current_two_point_byte_recovery_passed':True,'full_unattended_route_certified':False,
        'training_restarted_or_changed':False,'analysis_CPU_seconds':time.monotonic()-start}
    atomic_json(out,report)
    process=ROOT/'research/autonomy/TR12-process-analysis.json';backup=ROOT/'research/autonomy/TR12-process-analysis.before-cadence.json'
    assert not backup.exists();backup.write_bytes(process.read_bytes());data=read_json(process)
    data['historical_checkpoint_cadence']={'path':out.relative_to(ROOT).as_posix(),'sha256':sha256(out),
        'strict600s_compliance_certified':False,'maximum_file_mtime_gap_seconds':report['maximum_file_mtime_gap_seconds'],
        'current_two_point_recovery_separate_and_passed':True,'full_unattended_route_certified':False}
    atomic_json(process,data)
    print({'report':str(out),'maximum_gap_seconds':report['maximum_file_mtime_gap_seconds'],
        'gaps_over600':report['file_mtime_gaps_over600'],'strict600s_certified':False})
if __name__=='__main__':main()
