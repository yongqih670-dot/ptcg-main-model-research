"""Deliver the fixed official200-source pilot to the active private HDD4 runtime."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();assert os.environ['PTCG_HS1_RUN']==a.run
    run=ROOT/'runs'/a.run;phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS1'];binding=phase['pilot200']
    pilot=read_json(ROOT/binding['path']);assert sha256(ROOT/binding['path'])==binding['sha256'];config=phase['pilot_job_configuration']
    output=(ROOT/phase['protocol']['path']).parent/config.get('output_name','pilot200-aligned');files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    for path in [ROOT/binding['path'],ROOT/phase['training_deck_prior']['path'],ROOT/'scripts/hs1_label_audit_worker.py',ROOT/'ptcg_lab/public_cg/metadata.json',*[ROOT/row['path'] for row in pilot['episodes']]]:files[path.relative_to(ROOT).as_posix()]=path
    if output.exists():
        for path in output.rglob('*'):
            if path.is_file():files[path.relative_to(ROOT).as_posix()]=path
    p={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':config['ticket_seconds'],
        'case':'HS1_label_audit','pilot':binding,'output_folder':output.relative_to(ROOT).as_posix(),
        'minimum_aligned_BO3':180,'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-config['return_reserve_seconds'],
        'training_deck_prior':phase['training_deck_prior'],
        'download_seconds_max':config['return_reserve_seconds'],'artifact_bytes_max':2*2**30,'reserved_future_bytes':2*2**30,
        'allow_partial_evaluation':True,'allow_existing_output_prefix':True,'mutable_output_filenames':['index.json']}
    cache=[{'run_id':'20261114T103103Z_pb2-offline_audit_88834d','file_map':read_json(ROOT/'runs/20261114T103103Z_pb2-offline_audit_88834d/SOURCE_INPUTS.json')['files']}]
    for rid in phase['data_job_ids']:
        prior=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
        if rid!=a.run and prior.exists():cache.append({'run_id':rid,'file_map':read_json(prior)['files']})
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,'scripts/hs1_label_audit_worker.py',[output.relative_to(ROOT).as_posix()],cache)
    print({'complete':result['complete'],'aligned_BO3':result['aligned_BO3'],'rejected_BO3':result['rejected_BO3'],'optimizer_steps':0},flush=True)


if __name__=='__main__':main()
