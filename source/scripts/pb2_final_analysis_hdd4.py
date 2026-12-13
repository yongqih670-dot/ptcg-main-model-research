"""Collect all fixed native outcomes and run the pre-frozen inference on server CPU."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.freeze_PB2_main_scheme import ref
from scripts.pb2_final_scores import normalize
from pb2_hdd4_artifact_job import execute

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args()
    run=ROOT/'runs'/a.run;assert os.environ['PTCG_PB2_RUN']==a.run
    phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB2']
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111/final-native-v1'
    schedule=read_json(base/'FROZEN_SCHEDULE.json');rows=[]
    for role in ['parent','BC','C','D']:
        metrics=read_json(base/role/'metrics.json');assert metrics['complete'] and metrics['series_returned']==1700
        rows.extend(read_series(base/role/'series.jsonl'))
    scores=base/'ALL_FIXED_SCORES.json';assert not scores.exists()
    atomic_json(scores,normalize(rows,schedule))
    output=base/'analysis'
    files={'scripts/pb2_final_analysis_worker.py':ROOT/'scripts/pb2_final_analysis_worker.py',
           scores.relative_to(ROOT).as_posix():scores,phase['final_analysis_protocol']['path']:ROOT/phase['final_analysis_protocol']['path']}
    files.update({p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts})
    parameters={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':1800,
                'output_folder':output.relative_to(ROOT).as_posix(),'analysis':phase['final_analysis_protocol'],'scores':ref(scores),
                'reserved_future_bytes':32*2**20}
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,files,
                   'scripts/pb2_final_analysis_worker.py',[output.relative_to(ROOT).as_posix()])
    print({'complete':result['complete'],'classification':result['classification'],'actual_BO3':result['actual_complete_BO3']},flush=True)

if __name__=='__main__':main()
