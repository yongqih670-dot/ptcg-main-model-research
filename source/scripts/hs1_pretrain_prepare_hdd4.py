"""Prepare the frozen HS1 train/validation sources on the owned server."""
from pathlib import Path
import argparse,copy,json,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256,atomic_json
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    assert os.environ['PTCG_HS1_RUN']==args.run
    phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS1']
    config=phase['pretrain_prepare_configuration'];binding=config['manifest']
    assert sha256(ROOT/binding['path'])==binding['sha256']
    manifest=read_json(ROOT/binding['path']);assert {v['partition'] for v in manifest['episodes']}=={'train','validation'}
    output=Path(config['output_folder']);old=read_json(ROOT/config['reuse_v2_index']['path'])
    assert sha256(ROOT/config['reuse_v2_index']['path'])==config['reuse_v2_index']['sha256']
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    for path in [ROOT/binding['path'],ROOT/phase['training_deck_prior']['path'],ROOT/'scripts/hs1_label_audit_worker.py',
                 ROOT/'ptcg_lab/public_cg/metadata.json',*[ROOT/row['path'] for row in manifest['episodes']]]:
        files[path.relative_to(ROOT).as_posix()]=path
    # Reuse the same accepted v2 bytes; only their output path changes.
    rows=[];output_cache=[]
    for original in old['sources']:
        assert original['status']=='aligned';row=copy.deepcopy(original)
        for field in ('public','targets'):
            ref=original[field];path=ROOT/ref['path'];assert sha256(path)==ref['sha256']
            output_cache.append(ref)
            rel=(output/field/path.name).as_posix();row[field]['path']=rel;files[rel]=path
        rows.append(row)
    staged=ROOT/'runs'/args.run/'reused-v2-index.json'
    atomic_json(staged,{'schema':old['schema'],'pilot':binding,'sources':rows})
    files[(output/'index.json').as_posix()]=staged
    cache=[]
    for rid in phase['data_job_ids']:
        path=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
        if rid!=args.run and path.exists():cache.append({'run_id':rid,'file_map':read_json(path)['files']})
    cache.append({'run_id':config['reuse_v2_run'],'file_map':output_cache})
    profile=phase['data_storage_profile'];assert sha256(ROOT/profile['path'])==profile['sha256']
    parameters={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':config['ticket_seconds'],
        'case':'HS1_pretrain_prepare','pilot':binding,'training_deck_prior':phase['training_deck_prior'],
        'output_folder':output.as_posix(),'minimum_aligned_BO3':config['minimum_aligned_BO3'],
        'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-config['return_reserve_seconds'],
        'download_seconds_max':config['return_reserve_seconds'],'artifact_bytes_max':2*2**30,
        'reserved_future_bytes':2*2**30,'total_staging_growth_bytes':8*2**30,
        'hs1_storage_profile':read_json(ROOT/profile['path']),
        'allow_partial_evaluation':True,'allow_existing_output_prefix':True,'mutable_output_filenames':['index.json']}
    result=execute(ROOT,ROOT/'runs'/args.run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,
                   files,'scripts/hs1_label_audit_worker.py',[output.as_posix()],cache)
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
