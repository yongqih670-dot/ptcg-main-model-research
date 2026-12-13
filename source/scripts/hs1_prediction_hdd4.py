"""Source-bound server launcher for the small HS1 CPU predictor stage."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute
from hs1_prediction_recovery import callback


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    assert os.environ['PTCG_HS1_RUN']==args.run;run=ROOT/'runs'/args.run
    registration=read_json(run/'config.json');config=registration['operation_config']
    phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS1']
    for binding in [config['data_index'],phase['prediction_storage_profile'],phase['prediction_implementation']]:
        assert sha256(ROOT/binding['path'])==binding['sha256']
    for binding in config['training_source_hashes']:assert sha256(ROOT/binding['path'])==binding['sha256']
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    worker='scripts/hs1_prediction_test_worker.py' if registration['operation']=='prediction_test' else 'scripts/hs1_prediction_worker.py'
    files[worker]=ROOT/worker
    if registration['operation']=='prediction_test':files['scripts/hs1_label_audit_worker.py']=ROOT/'scripts/hs1_label_audit_worker.py'
    for binding in [config['data_index'],phase['training_deck_prior'],phase['protocol']]:files[binding['path']]=ROOT/binding['path']
    index=read_json(ROOT/config['data_index']['path']);outputs=[]
    selected=set(config.get('profile_episode_ids',[]))
    for row in index['sources']:
        if registration['operation']=='prediction_test':continue
        if row['status']!='aligned' or selected and row['episode_id'] not in selected:continue
        for field in ('public','targets'):
            binding=row[field];files[binding['path']]=ROOT/binding['path'];outputs.append(binding)
    cache=[]
    for role in ('data_job_ids','engineering_run_ids','training_run_ids'):
        for rid in phase[role]:
            source=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
            # SOURCE_INPUTS describes intent even when SSH failed before
            # staging. A service handle proves the control files were actually
            # materialized and hash checked; failed preflight capsules cannot
            # serve as caches.
            if rid!=args.run and source.exists() and (source.parent/'remote-job.json').exists():
                cache.append({'run_id':rid,'file_map':read_json(source)['files']})
    cache.append({'run_id':phase['pretrain_preparation_complete']['run_id'],'file_map':outputs})
    output=ROOT/config['output_folder']
    if output.exists():
        for path in output.rglob('*'):
            if path.is_file():files[path.relative_to(ROOT).as_posix()]=path
        if config.get('previous_run'):
            cache.append({'run_id':config['previous_run'],'file_map':[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p),'bytes':p.stat().st_size} for p in output.rglob('*') if p.is_file()]})
    if config.get('resume'):files[config['resume']['path']]=ROOT/config['resume']['path']
    parameters={**config,'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':config['ticket_seconds'],
        'protocol':phase['protocol'],'training_deck_prior':phase['training_deck_prior'],
        'poll_seconds':30,
        'hs1_storage_profile':read_json(ROOT/phase['prediction_storage_profile']['path']),
        'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-config['return_reserve_seconds'],
        'download_seconds_max':config['return_reserve_seconds'],'artifact_bytes_max':512*2**20,
        'reserved_future_bytes':2**30,'total_staging_growth_bytes':2*2**30,
        'allow_partial_evaluation':True,'allow_existing_output_prefix':True,
        'mutable_output_filenames':['selected-model.pt','selected-complete-state.pt','recovery-timeline.json']}
    if registration['operation']=='prediction_test':
        for binding in [config['test_manifest'],config['selection'],*config['models'].values()]:files[binding['path']]=ROOT/binding['path']
        for row in read_json(ROOT/config['test_manifest']['path'])['episodes']:files[row['path']]=ROOT/row['path']
        cache.append({'run_id':phase['prediction_models']['state']['run_id'],'file_map':[config['models']['state']]})
        cache.append({'run_id':phase['prediction_models']['history']['run_id'],'file_map':[config['models']['history']]})
    binding={key:parameters[key] for key in ('protocol','data_index','training_deck_prior','training_source_hashes')}
    binding['variant']=parameters.get('variant')
    progress=callback(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),run,binding,float(os.environ['PTCG_PB2_DEADLINE'])) if registration['role']=='training' else None
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,files,worker,[config['output_folder']],cache,progress_callback=progress)
    print(result,flush=True)


if __name__=='__main__':main()
