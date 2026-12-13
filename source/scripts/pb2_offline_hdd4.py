"""Stage only the original500 and sealed models; audit/teacher work stays on HDD4 CPU."""
from pathlib import Path
import argparse,os,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.freeze_PB2_main_scheme import ref
from pb2_hdd4_artifact_job import execute

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    s=read_json(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB2'];case=read_json(run/'config.json')['operation']
    assert case in ['offline_audit','offline_teacher'] and ph['offline_test_semantic_inspection_started']
    sealed=read_json(ROOT/ph['four_fixed_models_sealed']['path']);assert sha256(ROOT/ph['four_fixed_models_sealed']['path'])==ph['four_fixed_models_sealed']['sha256']
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111/offline500-v1';output=base/('audit' if case=='offline_audit' else 'teacher')
    config={'PB2_four_fixed_models':ph['four_fixed_models_sealed'],'PB2_frozen_test_models':sealed['models']}
    if case=='offline_audit' and ph.get('offline_audit_recovery_source'):
        source=ph['offline_audit_recovery_source'];assert sha256(ROOT/source['path'])==source['sha256']
        original=read_json(ROOT/source['path']);parameters=original['parameters'].copy()
        assert parameters['case']==case and parameters['project_root']==ACTIVE and parameters['project_id']==PROJECT
        assert all(parameters['offline_config'][key]==value for key,value in config.items())
        download=read_json(ROOT/'runs'/ph['offline_download_run_id']/'metrics.json')
        assert download['all500_downloaded'] and parameters['offline_config']['PB2_download_ledger']==download['download_ledger']
        parameters['work_deadline_unix']=float(os.environ['PTCG_PB2_DEADLINE'])-3600
        if ph.get('offline_CPU_capacity_profile'):
            binding=ph['offline_CPU_capacity_profile'];assert sha256(ROOT/binding['path'])==binding['sha256']
            parameters['offline_storage_profile']=read_json(ROOT/binding['path'])
        static=read_json(ROOT/'runs/20261111T120021Z_pb2-opponent-bc-science-003_54168f/remote-training-manifest.json')
        result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,{},
           'scripts/pb2_offline_server_worker.py',[output.relative_to(ROOT).as_posix()],
           [{'run_id':'20261111T120021Z_pb2-opponent-bc-science-003_54168f','file_map':static['file_map']}],
           frozen_input_recovery=source)
        print({'case':case,'complete':result['complete'],'original500_capsule_reused':True},flush=True)
        return
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    def add(p):
        p=Path(p);files[p.relative_to(ROOT).as_posix()]=p
    for name in ['scripts/pb2_offline_server_worker.py','scripts/pb2_offline_test_core.py','scripts/pb1_evaluate.py',
       'research/autonomy/state.json','ptcg_lab/public_cg/metadata.json',ph['main_science_protocol']['path'],ph['four_fixed_models_sealed']['path']]:add(ROOT/name)
    for spec in sealed['models'].values():
        for name in spec['files']:add(ROOT/spec['path']/name)
    cache_sources=[]
    if case=='offline_audit':
        reservation=read_json(ROOT/ph['offline_test_reservation']['path']);split=read_json(ROOT/ph['supervision_split']['path'])
        for reference in [ph['offline_test_reservation'],ph['supervision_split'],split['audit_series'],reservation['development_corpus'],*reservation['exposed_metadata']]:add(ROOT/reference['path'])
        download=ROOT/'runs'/ph['offline_download_run_id'];metrics=read_json(download/'metrics.json')
        config.update(PB2_download_ledger=metrics['download_ledger'],original_download_exit_code=metrics['original_download_exit_code'])
        add(ROOT/config['PB2_download_ledger']['path'])
        for row in read_json(ROOT/config['PB2_download_ledger']['path'])['complete_files']:add(ROOT/row['path'])
    else:
        audit=ROOT/'runs'/ph['offline_audit_run_id'];metrics=read_json(audit/'metrics.json');assert metrics['complete']
        # All four sealed bundles already exist in the completed audit control.
        cache_sources.append({'run_id':audit.name,'file_map':read_json(audit/'SOURCE_INPUTS.json')['files']})
        config['PB2_offline_test_index']=metrics['test_index'];index=read_json(ROOT/metrics['test_index']['path']);add(ROOT/metrics['test_index']['path'])
        for group in index['groups']:
            for game in group['games']:add(ROOT/game['arrays']['path'])
        cached=[]
        for rel,path in files.items():
            if path.is_relative_to(base/'audit'):cached.append({'path':rel,'sha256':sha256(path),'bytes':path.stat().st_size})
        cache_sources.append({'run_id':audit.name,'file_map':cached})
        if output.exists():
            for p in output.iterdir():
                if p.is_file():add(p)
    static=read_json(ROOT/'runs/20261111T120021Z_pb2-opponent-bc-science-003_54168f/remote-training-manifest.json')
    cache_sources.append({'run_id':'20261111T120021Z_pb2-opponent-bc-science-003_54168f','file_map':static['file_map']})
    reserve=3600 if case=='offline_audit' else 600
    parameters={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':21600,
       'case':case,'offline_config':config,'output_folder':output.relative_to(ROOT).as_posix(),
       'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-reserve,'download_seconds_max':reserve,
       'artifact_bytes_max':4*2**30,'reserved_future_bytes':8*2**30 if case=='offline_audit' else 128*2**20,
       'allow_partial_evaluation':case=='offline_teacher','allow_existing_output_prefix':case=='offline_teacher',
       'mutable_output_filenames':['teacher-checkpoint.json','teacher-per-BO3.json','progress.json'] if case=='offline_teacher' else []}
    if ph.get('offline_CPU_capacity_profile'):
        binding=ph['offline_CPU_capacity_profile'];assert sha256(ROOT/binding['path'])==binding['sha256']
        parameters['offline_storage_profile']=read_json(ROOT/binding['path'])
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,files,
       'scripts/pb2_offline_server_worker.py',[output.relative_to(ROOT).as_posix()],cache_sources)
    print({'case':case,'complete':result['complete'],'server_CPU_only':True,'new_optimizer_steps':0},flush=True)

if __name__=='__main__':main()
