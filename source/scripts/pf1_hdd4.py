"""Stage only bound PF1 deltas through the accepted owned-HDD4 job service."""
from pathlib import Path
import argparse,json,math,os,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_hdd4_artifact_job import execute
from pb2_remote_transport import bounded_rpc,render
from pf1_recovery import callback

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();assert os.environ['PTCG_PF1_RUN']==args.run
    run=ROOT/'runs'/args.run;registration=read_json(run/'config.json');cfg=registration['operation_config'];state=read_json(ROOT/'research/autonomy/state.json');h=state['forward_phases']['PF1'];config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');deadline=float(os.environ['PTCG_PB2_DEADLINE']);role=registration['role'];gpu_role=role!='evaluation'
    config={**config,'PF1_live_control_retry':True}
    profile=read_json(ROOT/h['prediction_storage_profile']['path']);prior=state['forward_phases']['HS2'];control=ACTIVE+'/jobs/'+prior['data_preparation_complete']['run_id']+'/control'
    capacity=bounded_rpc(config,render("import sys,json,shutil;sys.path.insert(0,CONTROL);from ptcg_lab.server_workspace import owned_root,observed_bytes;root=owned_root(ROOT_PATH,PROJECT_ID);used,retained,cached=observed_bytes(root,PROFILE);print(json.dumps({'workspace_bytes':used,'retained_old_bytes':retained,'free_bytes':shutil.disk_usage(root).free}))",CONTROL=control,ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,PROFILE=profile),run,deadline,65,True)
    atomic_json(run/'ACTUAL_PRE_JOB_STORAGE.json',capacity);growth=cfg['expected_growth_bytes'];assert capacity['free_bytes']-growth>=20*2**30
    needed=math.ceil((capacity['workspace_bytes']+1.3*growth)/(8*2**30))*8*2**30
    if needed>profile['hard_max_bytes']:
        profile={**profile,'hard_max_bytes':needed,'warning_bytes':needed-8*2**30};path=run/'PF1-STORAGE-PROFILE.json';atomic_json(path,profile);s=read_json(ROOT/'research/autonomy/state.json');assert s['active_run_id']==args.run;s['forward_phases']['PF1']['prediction_storage_profile']=ref(path);atomic_json(ROOT/'research/autonomy/state.json',s);h=s['forward_phases']['PF1'];atomic_json(run/'FORWARD_CAPACITY_AMENDMENT.json',{'at':utcnow(),'authority':h['authority'],'observed_workspace_bytes':capacity['workspace_bytes'],'measured_next_growth_bytes':growth,'remaining_need_plus30pct':True,'old_profiles_and_free20GiB_unchanged':True})
    gpu=''
    if gpu_role:
        probe=bounded_rpc(config,"import subprocess,json;g=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,name,memory.free,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines();a=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines();print(json.dumps({'GPUs':g,'compute':a}))",run,deadline,35,True);atomic_json(run/'GPU_ADMISSION_OBSERVATION.json',probe);candidates={}
        for line in probe['GPUs']:
            index,uuid,name,free,total=[v.strip() for v in line.split(',')]
            if int(index) in (4,5,6,7) and int(free)>=4096:candidates[int(index)]={'uuid':uuid,'free_MiB':int(free),'model':name}
        busy={v.split(',')[0].strip() for v in probe['compute'] if ',' in v};chosen=next((i for i in (7,6,5,4) if i in candidates and candidates[i]['uuid'] not in busy),None)
        if chosen is None:chosen=next((i for i in (7,6,5,4) if i in candidates),None)
        assert chosen is not None,'No runnable authorized shared GPU; preserve all source state';gpu=candidates[chosen]['uuid']
    protocol=read_json(ROOT/h['protocol']['path']);schema=read_json(ROOT/h['feature_schema']['path'])
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    for name in ['scripts/pf1_train_worker.py','scripts/pf1_evaluation_worker.py','scripts/hs1_prediction_worker.py','ptcg_lab/public_cg/metadata.json']:
        if (ROOT/name).exists():files[name]=ROOT/name
    bindings=[*h['source_hashes'],h['authority'],h['protocol'],h['feature_schema'],h['engine_manifest_binding'],schema['fixed_projections'],*h['initial_CPU_origins'].values(),protocol['predictor'],protocol['training_prior'],protocol['predictor_card_protocol'],protocol['training']['frozen_opponents']]
    if h.get('GPU_difference_acceptance'):bindings.append(h['GPU_difference_acceptance'])
    if cfg.get('schedule'):bindings.append(cfg['schedule'])
    if cfg.get('analysis_inputs'):bindings.extend(cfg['analysis_inputs'].values())
    if cfg.get('policy_model'):bindings.append(cfg['policy_model'])
    if cfg.get('matched_startup_amendment'):bindings.append(cfg['matched_startup_amendment'])
    if cfg.get('execution_repair'):bindings.append(cfg['execution_repair'])
    panel=read_json(ROOT/protocol['training']['frozen_opponents']['path'])['opponents'];folders={protocol['D_bundle'],*[v['path'] for v in panel]}
    if cfg.get('schedule'):
        schedule=read_json(ROOT/cfg['schedule']['path']);folders.update(v['policy']['path'] for v in schedule['opponents'].values())
        candidate=schedule['policies'][cfg['arm']]
        if cfg['arm'] in ('S3','S4'):
            assert candidate['head']==schedule['fixed_endpoints'][cfg['arm']]==h['arms'][cfg['arm']]['endpoint']
            bindings.append(candidate['head'])
    for folder in folders:
        for f in (ROOT/folder).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':files[f.relative_to(ROOT).as_posix()]=f
    for binding in bindings:assert sha256(ROOT/binding['path'])==binding['sha256'];files[binding['path']]=ROOT/binding['path']
    output=ROOT/cfg['output_folder']
    if output.exists():
        for f in output.rglob('*'):
            if f.is_file():files[f.relative_to(ROOT).as_posix()]=f
    caches=[];mutable={'series.jsonl','metrics.json','model.pt','recovery-timeline.json','ROLLOUT_MANIFEST.json','EXACT_ORIGIN_RESTORED.json','WHOLE_BO3_TAIL_ADOPTED.json'}
    for ph in ('HS1','HS2','PF1'):
        phase=state['forward_phases'][ph];ids=[*phase.get('data_job_ids',[]),*phase.get('data_run_ids',[]),*phase['engineering_run_ids'],*phase['training_run_ids'],*phase['evaluation_run_ids']]
        for rid in ids:
            src=ROOT/'runs'/rid/'SOURCE_INPUTS.json'
            if rid!=args.run and src.exists() and (src.parent/'remote-job.json').exists():caches.append({'run_id':rid,'file_map':[v for v in read_json(src)['files'] if not ('/PF1-prediction-input-20261118/' in v['path'] and Path(v['path']).name in mutable)]})
    if cfg.get('previous_run') and output.exists():
        previous_output=Path(cfg.get('previous_output_folder',cfg['output_folder']))
        file_map=[]
        for path in output.rglob('*'):
            if not path.is_file() or path.name in mutable:
                continue
            source_path=(previous_output/path.relative_to(output)).as_posix()
            file_map.append({'path':source_path,'bytes':path.stat().st_size,'sha256':sha256(path)})
        caches.append({'run_id':cfg['previous_run'],'file_map':file_map})
    if cfg.get('resume'):
        local=ROOT/cfg['resume']['path'];assert sha256(local)==cfg['resume']['sha256'];files[cfg['resume']['path']]=local
    p={**cfg,'project_root':ACTIVE,'project_id':PROJECT,'forward_phase':'PF1','compute_kind':'gpu' if gpu_role else 'cpu','gpu_uuid':gpu,'CPU_cores':2,'case':'PF1_GPU_difference' if role=='engineering' else 'PF1_train' if role=='training' else 'PF1_evaluation','engineering_only':role=='engineering','job_seconds_max':cfg['ticket_seconds'],'protocol':h['protocol'],'feature_schema':h['feature_schema'],'source_hashes':h['source_hashes'],'engine_manifest_binding':h['engine_manifest_binding'],'initial_origin':h['initial_CPU_origins'].get(cfg['arm']),'GPU_difference_acceptance':h.get('GPU_difference_acceptance'),
        'hs1_storage_profile':profile,'work_deadline_unix':deadline-cfg['return_reserve_seconds'],'download_seconds_max':cfg['return_reserve_seconds'],'artifact_bytes_max':4*2**30,'reserved_future_bytes':growth,'total_staging_growth_bytes':growth,'poll_seconds':15,'allow_partial_evaluation':True,'allow_existing_output_prefix':True,'mutable_output_filenames':['metrics.json','model.pt','recovery-timeline.json','ROLLOUT_MANIFEST.json','EXACT_ORIGIN_RESTORED.json']}
    receive=None
    if gpu_role:
        binding={k:p[k] for k in ('protocol','feature_schema','source_hashes','arm','engineering_only')}
        if p.get('matched_startup_amendment'):binding['matched_startup_amendment']=p['matched_startup_amendment']
        receive=callback(config,run,binding,deadline)
    worker='scripts/pf1_train_worker.py' if gpu_role else 'scripts/pf1_evaluation_worker.py';result=execute(ROOT,run,config,p,files,worker,[cfg['output_folder']],caches,progress_callback=receive)
    print(json.dumps({k:result.get(k) for k in ('case','arm','complete','accepted','effective_unique','optimizer_steps','BO3_cursor')}),flush=True)

if __name__=='__main__':main()
