"""Reapply the original frozen statistics to the separately corrected baseline."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.freeze_PB2_main_scheme import ref
from scripts.pb2_baseline_scores import merge
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();assert os.environ['PTCG_PB2_RUN']==a.run
    run=ROOT/'runs'/a.run;phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB2'];binding=phase['baseline_repair']['protocol']
    path=ROOT/binding['path'];assert sha256(path)==binding['sha256'];protocol=read_json(path);base=path.parent
    rows=[]
    for role in ['parent','BC']:rows.extend(read_series(ROOT/protocol['output_folder']/role/'series.jsonl'))
    for reference in [protocol['original_scores'],protocol['original_schedule']]:assert sha256(ROOT/reference['path'])==reference['sha256']
    scores,changes=merge(read_json(ROOT/protocol['original_scores']['path']),rows,read_json(ROOT/protocol['original_schedule']['path']),protocol['selected_failed_slots'])
    score_path=base/'CORRECTED_FIXED_SCORES.json';assert not score_path.exists();atomic_json(score_path,scores)
    provenance=base/'CORRECTION_PROVENANCE.json';atomic_json(provenance,{'protocol':binding,'original_error_rows_retained_in_original_archive':True,'unchanged_original_valid_rows':6560,'corrected_slots':changes})
    exploratory=base/'POSTHOC_PPO_DIAGNOSTIC_COMPARISONS.json'
    output=base/'analysis';files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    for file in [ROOT/'scripts/pb2_final_analysis_worker.py',score_path,provenance,path,ROOT/protocol['analysis_protocol']['path']]:files[file.relative_to(ROOT).as_posix()]=file
    assert exploratory.exists();files[exploratory.relative_to(ROOT).as_posix()]=exploratory
    p={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':1800,'case':'baseline_analysis',
        'output_folder':output.relative_to(ROOT).as_posix(),'analysis':protocol['analysis_protocol'],'scores':ref(score_path),
        'correction_protocol':binding,'correction_provenance':ref(provenance),'original_invalid_analysis':protocol['original_analysis'],
        'exploratory_PPO_comparisons':ref(exploratory),
        'reserved_future_bytes':32*2**20,'download_seconds_max':300}
    cache=[{'run_id':'20261114T103103Z_pb2-offline_audit_88834d','file_map':read_json(ROOT/'runs/20261114T103103Z_pb2-offline_audit_88834d/SOURCE_INPUTS.json')['files']}]
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,'scripts/pb2_final_analysis_worker.py',[output.relative_to(ROOT).as_posix()],cache)
    print({'complete':result['complete'],'classification':result['classification'],'actual_BO3':result['actual_complete_BO3']},flush=True)


if __name__=='__main__':main()
