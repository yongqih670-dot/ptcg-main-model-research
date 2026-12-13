"""Stage new predictor differences; train from the resident frozen big split."""
from pathlib import Path
import argparse,os,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute
from pb2_remote_transport import bounded_rpc,render
from hs2_prediction_recovery import callback


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();assert os.environ['PTCG_HS2_MODEL_RUN']==args.run
    run=ROOT/'runs'/args.run;registration=read_json(run/'config.json');cfg=registration['operation_config'];h=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS2'];config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    for binding in cfg['training_source_hashes']:assert sha256(ROOT/binding['path'])==binding['sha256']
    source_control=ACTIVE+'/jobs/'+h['data_preparation_complete']['run_id']+'/control'
    current_profile=read_json(ROOT/h['prediction_storage_profile']['path'])
    capacity=bounded_rpc(config,render("""import sys,json,shutil
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(ROOT_PATH,PROJECT_ID);used,retained,cached=observed_bytes(root,PROFILE)
print(json.dumps({'workspace_bytes':used,'retained_old_bytes':retained,'free_bytes':shutil.disk_usage(root).free}))
""",CONTROL=source_control,ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,PROFILE=current_profile),run,deadline,65,True);atomic_json(run/'ACTUAL_PRE_JOB_STORAGE.json',capacity)
    import math
    needed=math.ceil((capacity['workspace_bytes']+cfg['expected_growth_bytes']*1.3)/(8*2**30))*8*2**30
    assert capacity['free_bytes']-cfg['expected_growth_bytes']>=20*2**30
    if needed>current_profile['hard_max_bytes']:
        replacement={**current_profile,'hard_max_bytes':needed,'warning_bytes':needed-8*2**30};path=run/'HS2-PREDICTION-STORAGE-PROFILE.json';atomic_json(path,replacement)
        state=read_json(ROOT/'research/autonomy/state.json');assert state['active_run_id']==args.run
        previous=state['forward_phases']['HS2']['prediction_storage_profile'];state['forward_phases']['HS2']['prediction_storage_profile']={'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)};atomic_json(ROOT/'research/autonomy/state.json',state)
        latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest['HS2']=state['forward_phases']['HS2'];atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
        atomic_json(run/'FORWARD_STORAGE_AMENDMENT.json',{'authority':h['authority'],'previous':previous,'new':state['forward_phases']['HS2']['prediction_storage_profile'],'actual_workspace_bytes':capacity['workspace_bytes'],'next_job_growth_bytes':cfg['expected_growth_bytes'],'need_plus30pct':True,'free20GiB_and_old_profiles_retained':True})
        h=state['forward_phases']['HS2']
    probe=bounded_rpc(config,"""import json,subprocess
g=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.free,memory.total','--format=csv,noheader,nounits'],text=True,capture_output=True,check=True,timeout=10).stdout.splitlines()
a=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits'],text=True,capture_output=True,check=True,timeout=10).stdout.splitlines()
print(json.dumps({'GPU':g,'compute':a}))
""",run,deadline,35,True);atomic_json(run/'GPU_ADMISSION_OBSERVATION.json',probe)
    candidates={}
    for line in probe['GPU']:
        index,uuid,free,total=[v.strip() for v in line.split(',')]
        if int(index) in (4,5,6,7) and int(free)>=6144:candidates[int(index)]={'uuid':uuid,'free_MiB':int(free),'total_MiB':int(total)}
    if cfg.get('gpu_uuid'):
        gpu=cfg['gpu_uuid'];assert any(v['uuid']==gpu for v in candidates.values()),'Frozen profile GPU temporarily lacks runnable capacity; keep original state'
    else:
        busy={line.split(',')[0].strip() for line in probe['compute'] if ',' in line}
        chosen=next((i for i in (7,6,5,4) if i in candidates and candidates[i]['uuid'] not in busy),None)
        if chosen is None:chosen=next((i for i in (7,6,5,4) if i in candidates),None)
        assert chosen is not None,'No currently runnable authorized GPU';gpu=candidates[chosen]['uuid']
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    for name in ['scripts/hs2_prediction_worker.py','scripts/hs1_prediction_worker.py','ptcg_lab/public_cg/metadata.json']:files[name]=ROOT/name
    recovery_control=h.get('recovery_control')
    if recovery_control:
        for binding in recovery_control['sources']:
            assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
        binding=recovery_control['CPU_acceptance']['metrics']
        assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    for binding in [h['protocol'],h['complete_data_index'],h['training_deck_prior'],h['model_protocol']]:
        assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    output=ROOT/cfg['output_folder']
    if output.exists():
        for file in output.rglob('*'):
            if file.is_file():files[file.relative_to(ROOT).as_posix()]=file
    if cfg.get('resume'):
        # The identical original complete state already exists in its owned
        # source job. Pin its full SHA and stage it by a verified hard link.
        local=ROOT/cfg['resume']['path'];assert sha256(local)==cfg['resume']['sha256']
    caches=[]
    for rid in [*h['data_run_ids'],*h['engineering_run_ids'],*h['training_run_ids']]:
        source=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
        if rid!=args.run and source.exists() and (source.parent/'remote-job.json').exists():caches.append({'run_id':rid,'file_map':read_json(source)['files']})
    if cfg.get('previous_run'):
        caches.append({'run_id':cfg['previous_run'],'file_map':[{'path':f.relative_to(ROOT).as_posix(),'sha256':sha256(f),'bytes':f.stat().st_size} for f in output.rglob('*') if f.is_file()]})
    p={**cfg,'project_root':ACTIVE,'project_id':PROJECT,'forward_phase':'HS2','compute_kind':'gpu','gpu_uuid':gpu,'CPU_cores':2,
       'case':'HS2_gpu_profile' if registration['variant']=='profile' else 'HS2_train_'+registration['variant'],'job_seconds_max':cfg['ticket_seconds'],
       'protocol':h['protocol'],'data_index':h['complete_data_index'],'training_deck_prior':h['training_deck_prior'],'model_protocol':h['model_protocol'],
       'hs1_storage_profile':read_json(ROOT/h['prediction_storage_profile']['path']),'work_deadline_unix':deadline-cfg['return_reserve_seconds'],
       'download_seconds_max':cfg['return_reserve_seconds'],'artifact_bytes_max':512*2**20,'reserved_future_bytes':cfg['expected_growth_bytes'],'total_staging_growth_bytes':cfg['expected_growth_bytes'],
       'poll_seconds':15,'allow_partial_evaluation':True,'allow_existing_output_prefix':True,'mutable_output_filenames':['selected-model.pt','selected-complete-state.pt','recovery-timeline.json']}
    binding={key:p[key] for key in ('protocol','data_index','training_deck_prior','model_protocol','training_source_hashes','cache_binding')};binding['variant']=p.get('variant')
    receive=callback(config,run,binding,deadline) if registration['role']=='training' else None
    worker='scripts/hs2_prediction_worker.py'
    if recovery_control:
        p['recovery_control']=recovery_control;worker='scripts/hs2_prediction_recovery_worker.py'
    result=execute(ROOT,run,config,p,files,worker,[cfg['output_folder']],caches,progress_callback=receive)
    print({'case':result['case'],'complete':result['complete'],'optimizer_steps':result.get('optimizer_steps'),'GPU_uuid':gpu},flush=True)


if __name__=='__main__':main()
