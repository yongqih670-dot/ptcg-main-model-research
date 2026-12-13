"""Stage bound HS2 tests/search policies; keep original resident archives."""
from pathlib import Path
import argparse,math,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute
from pb2_remote_transport import bounded_rpc,render


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();assert os.environ['PTCG_HS2_EVALUATION_RUN']==args.run
    run=ROOT/'runs'/args.run;registration=read_json(run/'config.json');cfg=registration['operation_config'];operation=registration['operation']
    h=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS2'];config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    profile=read_json(ROOT/h['prediction_storage_profile']['path']);control=ACTIVE+'/jobs/'+h['data_preparation_complete']['run_id']+'/control'
    capacity=bounded_rpc(config,render("""import sys,json,shutil
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(ROOT_PATH,PROJECT_ID);used,retained,cached=observed_bytes(root,PROFILE)
print(json.dumps({'workspace_bytes':used,'retained_old_bytes':retained,'free_bytes':shutil.disk_usage(root).free}))
""",CONTROL=control,ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,PROFILE=profile),run,deadline,65,True)
    atomic_json(run/'ACTUAL_PRE_JOB_STORAGE.json',capacity);growth=cfg['expected_growth_bytes'];assert capacity['free_bytes']-growth>=20*2**30
    needed=math.ceil((capacity['workspace_bytes']+growth*1.3)/(8*2**30))*8*2**30
    cases=['HS2_gpu_profile','HS2_train_large','HS2_train_small','HS2_test','HS2_search_profile','HS2_search_native']
    if needed>profile['hard_max_bytes'] or profile['allowed_cases']!=cases:
        replacement={**profile,'hard_max_bytes':max(needed,profile['hard_max_bytes']),'warning_bytes':max(needed,profile['hard_max_bytes'])-8*2**30,'allowed_cases':cases}
        path=run/'HS2-EVALUATION-STORAGE-PROFILE.json';atomic_json(path,replacement)
        s=read_json(ROOT/'research/autonomy/state.json');assert s['active_run_id']==args.run
        s['forward_phases']['HS2']['prediction_storage_profile']={'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)};atomic_json(ROOT/'research/autonomy/state.json',s)
        latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest['HS2']=s['forward_phases']['HS2'];atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
        atomic_json(run/'FORWARD_STORAGE_AMENDMENT.json',{'authority':h['authority'],'actual_workspace_bytes':capacity['workspace_bytes'],'measured_next_growth_bytes':growth,'need_plus30pct':True,'old_profiles_and_free20GiB_retained':True});profile=replacement
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    refs=[h['protocol'],h['prediction_selection'],h['complete_data_index'],h['training_deck_prior'],h['model_protocol'],h['data_roster'],h['packages']]
    specs=[]
    if operation=='test':refs.append(h['test_protocol'])
    else:
        refs.append(h['search_template']);template=read_json(ROOT/h['search_template']['path']);refs.extend([template['predictor'],template['prediction_admission']]);specs=[template['D'],template['profile_opponent']['policy']]
        if cfg.get('schedule'):
            refs.append(cfg['schedule']);plan=read_json(ROOT/cfg['schedule']['path']);refs.append(plan['search_protocol']);specs.extend(v['policy'] for v in plan['opponents'].values())
    selection=read_json(ROOT/h['prediction_selection']['path']);refs.extend([*selection['models'].values(),selection['historical_model']])
    for binding in refs:
        assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    for spec in specs:
        for file in (ROOT/spec['path']).rglob('*'):
            if file.is_file() and '__pycache__' not in file.parts and file.suffix!='.pyc':files[file.relative_to(ROOT).as_posix()]=file
    for binding in cfg.get('analysis_inputs',{}).values():
        assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    for name in ['scripts/hs2_prediction_test_worker.py','scripts/hs2_prepare_worker.py','scripts/hs2_search_worker.py','scripts/hs1_search_worker.py','ptcg_lab/public_cg/metadata.json']:files[name]=ROOT/name
    output=ROOT/cfg['output_folder']
    if output.exists():
        for file in output.rglob('*'):
            if file.is_file():files[file.relative_to(ROOT).as_posix()]=file
    state=read_json(ROOT/'research/autonomy/state.json');old=state['forward_phases']['HS1'];cache=[]
    for rid in [*old['data_job_ids'],*old['engineering_run_ids'],*old['evaluation_run_ids'],*h['data_run_ids'],*h['engineering_run_ids'],*h['training_run_ids'],*h['evaluation_run_ids']]:
        source=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
        if rid!=args.run and source.exists() and (source.parent/'remote-job.json').exists():cache.append({'run_id':rid,'file_map':read_json(source)['files']})
    for model in h['models'].values():
        binding=model['model'];cache.append({'run_id':model['run_id'],'file_map':[{**binding,'bytes':(ROOT/binding['path']).stat().st_size}]})
    if cfg.get('previous_run'):cache.append({'run_id':cfg['previous_run'],'file_map':[{'path':f.relative_to(ROOT).as_posix(),'sha256':sha256(f),'bytes':f.stat().st_size} for f in output.rglob('*') if f.is_file()]})
    parameters={**cfg,'case':'HS2_'+operation,'forward_phase':'HS2','project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':2,'job_seconds_max':cfg['ticket_seconds'],
        'selection':h['prediction_selection'],'models':selection['models'],'test_protocol':h['test_protocol'],'data_index':h['complete_data_index'],'roster':h['data_roster'],'packages':h['packages'],
        'training_deck_prior':h['training_deck_prior'],'model_protocol':h['model_protocol'],'template':h.get('search_template'),
        'hs1_storage_profile':profile,'work_deadline_unix':deadline-cfg['return_reserve_seconds'],'download_seconds_max':cfg['return_reserve_seconds'],
        'artifact_bytes_max':4*2**30,'reserved_future_bytes':growth,'total_staging_growth_bytes':growth,'allow_existing_output_prefix':True,'allow_partial_evaluation':True,
        'poll_seconds':30,'mutable_output_filenames':['metrics.json']}
    worker='scripts/hs2_prediction_test_worker.py' if operation=='test' else 'scripts/hs2_search_worker.py'
    result=execute(ROOT,run,config,parameters,files,worker,[cfg['output_folder']],cache);print({k:result.get(k) for k in ('case','complete','accepted','processed_BO3','series_returned')},flush=True)


if __name__=='__main__':main()
