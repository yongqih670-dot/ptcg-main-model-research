"""Stage only frozen policies and new search differences on the owned HDD4."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    assert os.environ['PTCG_HS1_RUN']==args.run;run=ROOT/'runs'/args.run
    phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS1'];cfg=read_json(run/'config.json')['operation_config']
    template_binding=phase['search_template'];assert sha256(ROOT/template_binding['path'])==template_binding['sha256'];template=read_json(ROOT/template_binding['path'])
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    refs=[template_binding,template['predictor'],template['prediction_admission']]
    specs=[template['D'],template['profile_opponent']['policy']]
    if cfg.get('schedule'):
        refs.append(cfg['schedule']);plan=read_json(ROOT/cfg['schedule']['path']);refs.append(plan['search_protocol']);specs.extend(r['policy'] for r in plan['opponents'].values())
    for ref in refs:
        assert sha256(ROOT/ref['path'])==ref['sha256'];files[ref['path']]=ROOT/ref['path']
    for spec in specs:
        for f in (ROOT/spec['path']).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':files[f.relative_to(ROOT).as_posix()]=f
    for name in ['scripts/hs1_search_worker.py','ptcg_lab/public_cg/metadata.json']:files[name]=ROOT/name
    output=ROOT/cfg['output_folder']
    if output.exists():
        for f in output.rglob('*'):
            if f.is_file():files[f.relative_to(ROOT).as_posix()]=f
    cache=[]
    for rid in [*phase['data_job_ids'],*phase['engineering_run_ids'],*phase['training_run_ids'],*phase['evaluation_run_ids'],
                '20261113T082142Z_pb2-final_native_2c05cc','20261113T183210Z_pb2-final_native_7cc436','20261114T040620Z_pb2-final_native_ebd5f8']:
        source=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
        if rid!=args.run and source.exists() and (source.parent/'remote-job.json').exists():cache.append({'run_id':rid,'file_map':read_json(source)['files']})
    cache.append({'run_id':phase['prediction_models']['history']['run_id'],'file_map':[template['predictor']]})
    if cfg.get('previous_run'):
        cache.append({'run_id':cfg['previous_run'],'file_map':[{'path':f.relative_to(ROOT).as_posix(),'bytes':f.stat().st_size,'sha256':sha256(f)} for f in output.rglob('*') if f.is_file()]})
    if cfg.get('analysis_inputs'):
        for arm,binding in cfg['analysis_inputs'].items():
            assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
            cache.append({'run_id':phase['search_completed'][arm]['run_id'],'file_map':[binding]})
    profile=phase['search_storage_profile'];assert sha256(ROOT/profile['path'])==profile['sha256']
    p={**cfg,'template':template_binding,'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':2,'job_seconds_max':cfg['ticket_seconds'],
        'hs1_storage_profile':read_json(ROOT/profile['path']),'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-cfg['return_reserve_seconds'],
        'download_seconds_max':cfg['return_reserve_seconds'],'artifact_bytes_max':4*2**30,'reserved_future_bytes':cfg.get('output_reserve_bytes',2*2**30),
        'total_staging_growth_bytes':cfg.get('staging_growth_bytes',2*2**30),'allow_existing_output_prefix':True,'allow_partial_evaluation':True,
        'poll_seconds':30,'mutable_output_filenames':['metrics.json']}
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,'scripts/hs1_search_worker.py',[cfg['output_folder']],cache)
    print({'case':result['case'],'complete':result['complete'],'accepted':result.get('accepted'),'series_returned':result.get('series_returned')},flush=True)


if __name__=='__main__':main()
