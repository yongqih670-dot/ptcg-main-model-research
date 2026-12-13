"""Stage small immutable HS2 metadata; official packages download directly."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();assert os.environ['PTCG_HS2_RUN']==args.run
    state=read_json(ROOT/'research/autonomy/state.json');h=state['forward_phases']['HS2'];cfg=h['prepare_configuration'];files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    for binding in [h['data_roster'],h['packages'],cfg['download_tickets'],cfg['reuse_index']]:
        assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    for name in ['scripts/hs2_prepare_worker.py','ptcg_lab/public_cg/metadata.json']:files[name]=ROOT/name
    cache=[]
    for rid in state['forward_phases']['HS1']['data_job_ids']:
        f=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
        if f.exists() and (f.parent/'remote-job.json').exists():cache.append({'run_id':rid,'file_map':read_json(f)['files']})
    profile=h['data_storage_profile'];assert sha256(ROOT/profile['path'])==profile['sha256'];policy=read_json(ROOT/'research/autonomy/policy.json')
    p={**cfg,'project_root':ACTIVE,'project_id':PROJECT,'forward_phase':'HS2','case':'HS2_prepare','CPU_cores':2,'job_seconds_max':cfg['ticket_seconds'],
       'roster':h['data_roster'],'packages':h['packages'],'hs1_storage_profile':read_json(ROOT/profile['path']),
       'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-cfg['return_reserve_seconds'],'download_seconds_max':cfg['return_reserve_seconds'],
       'artifact_bytes_max':256*2**20,'reserved_future_bytes':cfg['expected_growth_bytes'],'total_staging_growth_bytes':cfg['expected_growth_bytes'],
       'raw_download_bytes_remaining':int((policy['budget']['raw_replay_download_gib_max']-state['budget_used']['raw_replay_download_gib'])*2**30),
       'allow_partial_evaluation':True,'allow_existing_output_prefix':False,'poll_seconds':30}
    result=execute(ROOT,ROOT/'runs'/args.run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,'scripts/hs2_prepare_worker.py',[cfg['output_folder']],cache)
    print({'complete':result['complete'],'aligned_training_BO3':result['aligned_training_BO3'],'reserved_test_BO3':result['reserved_test_BO3']},flush=True)


if __name__=='__main__':main()
