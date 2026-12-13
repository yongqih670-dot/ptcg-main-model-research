"""Finite same-source archive return using the accepted CPU transport."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    assert os.environ['PTCG_HS1_RUN']==args.run
    phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS1'];setting=read_json(ROOT/'runs'/args.run/'config.json')['operation_config']
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    worker='scripts/hs1_prediction_collect_worker.py';files[worker]=ROOT/worker
    source=ROOT/'runs'/setting['source_run'];mapping=read_json(source/'SOURCE_INPUTS.json')['files']
    cache=[{'run_id':setting['source_run'],'file_map':mapping}]
    profile=phase['prediction_storage_profile'];assert sha256(ROOT/profile['path'])==profile['sha256']
    p={**setting,'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':setting['ticket_seconds'],
        'case':'HS1_prediction_collect','hs1_storage_profile':read_json(ROOT/profile['path']),
        'download_seconds_max':1200,'artifact_bytes_max':512*2**20,'reserved_future_bytes':2**30,'total_staging_growth_bytes':2**30,
        'allow_existing_output_prefix':True,'mutable_output_filenames':['recovery-timeline.json']}
    allowed=[setting['output_folder'],read_json(source/'SOURCE_INPUTS.json')['parameters']['output_folder']]
    result=execute(ROOT,ROOT/'runs'/args.run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,worker,allowed,cache)
    print({'source_latest_optimizer_steps':result['source_latest_optimizer_steps'],'original_output_files':len(result['original_output_files'])},flush=True)


if __name__=='__main__':main()
