"""Reuse accepted per-file lossless archival for closed unreferenced data."""
from pathlib import Path
import argparse,ast,hashlib,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();run=ROOT/'runs'/a.run
    planpath=ROOT/'research/autonomy/activations/PB2-coverage-20261111/science010-recovery-20261112/lossless-capacity/CLOSED_SERVER_TRAJECTORY_PLAN.json'
    plan=read_json(planpath)
    from ptcg_lab.pb2_scope import AUTH,SERVER_PHASE_HARD_BYTES
    if plan['authority']!=AUTH or not 0<len(plan['rows'])<=256:raise ValueError('PB2 bounded closed archive plan required')
    # Recheck only the selected old local original-byte archives. Every server
    # original is additionally reconstructed/hash-checked before its release.
    from ptcg_lab.archive_compressed import verify_archive
    source=ROOT/'runs'/plan['source_run_id'];acks={}
    for file in (source/'online-archive'/source.name/'acks').glob('*.json'):
        row=read_json(file);acks[row['object']]=row
    for item in plan['rows']:
        relative=Path(item['canonical']).relative_to(Path('jobs')/source.name).as_posix();ack=acks[relative]
        if (ack['sha256'],ack['bytes'])!=(item['sha256'],item['bytes']):raise ValueError('Selected original local archive differs')
        verify_archive(source/'online-archive',ack)
    from ptcg_lab import tr15_server_archive as archive
    # Pure storage maintenance under current PB2 authority. The legacy argument
    # name does not reactivate any TR15 training or reset its old fees.
    head=archive.REMOTE_HEAD.replace('80*2**30',str(SERVER_PHASE_HARD_BYTES))
    old="if f!=canonical:assert digest(f,True)==(row['sha256'],row['bytes']),'Independent original alias full hash differs'"
    new="if f!=canonical and ident(f)[:2]!=ident(canonical)[:2]:assert digest(f,True)==(row['sha256'],row['bytes']),'Independent original alias full hash differs'"
    if old not in archive.REMOTE_BODY:raise ValueError('Accepted primitive changed')
    archive.REMOTE_HEAD=head;archive.REMOTE_BODY=archive.REMOTE_BODY.replace(old,new)
    atomic_json(run/'REUSED_LOSSLESS_PRIMITIVE.json',{'at':utcnow(),'authority':AUTH,
        'accepted_original_result':'runs/20261101T142355Z_tr15-closed-server-trajectory-gzip-256_2e1017/metrics.json',
        'archive_module_sha256':sha256(Path(archive.__file__)),
        'selected_plan':{'path':planpath.relative_to(ROOT).as_posix(),'sha256':sha256(planpath)},
        'current_phase_hard_limit_bytes':SERVER_PHASE_HARD_BYTES,'all_selected_local_originals_full_hash_rechecked':True,
        'only_skip_duplicate_second_hash_when_alias_is_the_same_inode':True,
        'full_source_encoded_and_decompressed_hash_and_ACK_before_release_preserved':True,
        'no_model_optimizer_checkpoint_or_recovery_reference_released':True,'new_GPU_raw':0})
    os.environ['PTCG_JOB_RUN_ID']=a.run;os.environ['PTCG_JOB_DEADLINE_UNIX']=os.environ['PTCG_PB2_DEADLINE']
    cfg=read_json(ROOT/'configs/pb2-opponent-bc-science-011.json')
    cfg.update(project_path=str(ROOT),TR15_authorization=AUTH,
        server_trajectory_plan={'path':planpath.relative_to(ROOT).as_posix(),'sha256':sha256(planpath)},
        retirement_module_sha256=sha256(Path(archive.__file__)))
    archive.run(cfg,run)
    print({'complete':True,'metrics':str(run/'metrics.json')},flush=True)

if __name__=='__main__':main()
