"""Stage a fixed corrective comparison, reusing the existing accepted C/D harness."""
from pathlib import Path
import argparse,os,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();assert os.environ['PTCG_PB2_RUN']==a.run
    run=ROOT/'runs'/a.run;phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB2'];binding=phase['baseline_repair']['protocol']
    protocol_path=ROOT/binding['path'];assert sha256(protocol_path)==binding['sha256'];protocol=read_json(protocol_path)
    schedule=read_json(ROOT/protocol['original_schedule']['path']);output=ROOT/protocol['output_folder']
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    def add(path):files[path.relative_to(ROOT).as_posix()]=path
    for name in ['scripts/pb2_baseline_repair_worker.py','scripts/pb2_final_native_worker.py',binding['path'],protocol['original_schedule']['path'],'ptcg_lab/public_cg/metadata.json']:add(ROOT/name)
    specs=[schedule['policies'][role] for role in ['parent','BC']]+[schedule['opponents'][name]['policy'] for name in ['PB1-heldout-stock-grass','PB1-heldout-parent-kangaskhan']]
    for spec in specs:
        for name in spec['files']:add(ROOT/spec['path']/name)
    if output.exists():
        for role in ['parent','BC']:
            for path in (output/role/'results').glob('*.json'):add(path)
            if (output/role/'series.jsonl').exists():add(output/role/'series.jsonl')
    cache_sources=[]
    for source in ['20261114T040620Z_pb2-final_native_ebd5f8','20261114T103103Z_pb2-offline_audit_88834d']:
        cache_sources.append({'run_id':source,'file_map':read_json(ROOT/'runs'/source/'SOURCE_INPUTS.json')['files']})
    total=float(os.environ['PTCG_PB2_DEADLINE'])-time.time();assert total>protocol['native_ticket_seconds_max']-90
    parameters={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':2,'job_seconds_max':3600,'case':'baseline_repair',
        'correction_protocol':binding,'output_folder':protocol['output_folder'],'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-1200,
        'download_seconds_max':1200,'artifact_bytes_max':2*2**30,'reserved_future_bytes':4*2**30,
        'allow_existing_output_prefix':True,'allow_partial_evaluation':True,'mutable_output_filenames':[]}
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,files,
        'scripts/pb2_baseline_repair_worker.py',[protocol['output_folder']],cache_sources)
    print({'complete':result['complete'],'corrective_BO3':result['series_returned'],'errors':result['errors']},flush=True)


if __name__=='__main__':main()
