"""Frozen four-model native evaluation: server CPU, missing IDs only."""
from pathlib import Path
import argparse,copy,os,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.freeze_PB2_main_scheme import ref,freeze
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    s=read_json(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB2'];assert all(ph['arms'][r]['training_finished'] for r in ['BC','C','D'])
    assert ph['PPO_acceptance_complete'] and not ph.get('offline_test_semantic_inspection_started')
    protocol=read_json(ROOT/ph['main_science_protocol']['path']);assert sha256(ROOT/ph['main_science_protocol']['path'])==ph['main_science_protocol']['sha256']
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111';schedule_path=base/'final-native-v1/FROZEN_SCHEDULE.json'
    if not schedule_path.exists():
        parent=freeze(read_json(ROOT/'agents/learned/pb2-shared-support-v1/spec.json'));policies={'parent':parent}
        policies['BC']=freeze(read_json(ROOT/ph['arms']['BC']['exported_endpoint']['spec']['path']))
        for role in ['C','D']:
            seal=read_json(ROOT/ph['arms'][role]['latest_state_seal']['path']);assert seal['complete'] and not seal['engineering_only']
            export=ph['arms'][role]['exported_endpoint'];assert sha256(ROOT/export['model']['path'])==export['model']['sha256']
            policies[role]=freeze(read_json(ROOT/export['spec']['path']))
        for name,spec in policies.items():spec['id']=name;spec['model_sha256']=sha256(ROOT/spec['path']/'model.pt')
        for key in ['main_native_policy_deck_panel','final_analysis_protocol']:
            assert sha256(ROOT/ph[key]['path'])==ph[key]['sha256']
        panel=read_json(ROOT/ph['main_native_policy_deck_panel']['path']);analysis=read_json(ROOT/ph['final_analysis_protocol']['path'])
        atomic_json(schedule_path,{'at':utcnow(),'frozen_science_protocol':ph['main_science_protocol'],'policies':policies,
            'opponents':{r['policy']['id']:r for r in panel['opponents']},'cells':analysis['frozen_cell_definitions'],
            'policy_seed':protocol['evaluation_policy_seeds']['final_independent'],'all_four_models_sealed_before_native_or_test':True,'no_checkpoint_selection':True})
    schedule=read_json(schedule_path);assert schedule['frozen_science_protocol']==ph['main_science_protocol']
    candidate=ph['final_native_next_candidate'];assert candidate in ['parent','BC','C','D']
    isolation=ph.get('package_process_isolation_repair')
    if isolation:
        assert candidate in ['C','D'] and sha256(ROOT/isolation['path'])==isolation['sha256']
        assert read_json(ROOT/isolation['path'])['complete']
    for name,spec in schedule['policies'].items():assert sha256(ROOT/spec['path']/'model.pt')==spec['model_sha256']
    output=base/'final-native-v1'/candidate;output.mkdir(parents=True,exist_ok=True)
    prior=list((output/'results').glob('*.json'));target=sum(v['series_count'] for v in schedule['cells'] if v['candidate_id']==candidate)
    assert len(prior)<target
    total_seconds=int(float(os.environ['PTCG_PB2_DEADLINE']))-int(time.time());remaining=target-len(prior)
    native_zip_bytes=read_json(ROOT/'runs/20261112T172227Z_pb2-native_collect_9ca405/ORIGINAL_SOURCE_TERMINAL.json')['zip_bytes']
    # Actual355 new replays, measured return throughput including transport overhead.
    transfer=read_json(ROOT/'runs/20261112T172227Z_pb2-native_collect_9ca405/RESUMED_TRANSFER.json')
    throughput=(native_zip_bytes-32*2**20)/transfer['seconds'];bytes_per_BO3=native_zip_bytes/355
    return_measurements=[]
    if candidate=='D' and ph.get('original_C_archive_returned'):
        c_return=read_json(ROOT/ph['original_C_archive_returned']['path'])
        c_transfer=ROOT/'runs'/c_return['return_run_id']/'RESUMED_TRANSFER.json'
        bytes_per_BO3=max(bytes_per_BO3,c_return['full_archive_bytes']/1700)
        throughput=min(throughput,c_return['full_archive_bytes']/read_json(c_transfer)['seconds'])
        bc_transfer=ROOT/'runs/20261113T170441Z_pb2-final_native_collect_e18de2/RESUMED_TRANSFER.json'
        throughput=min(throughput,997798107/read_json(bc_transfer)['seconds'])
        return_measurements=[ref(c_transfer),ref(bc_transfer)]
    return_reserve=max(600,int(1.3*remaining*bytes_per_BO3/throughput)+180)
    assert return_reserve+300<total_seconds
    p={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':2,'job_seconds_max':21600,'artifact_bytes_max':4*2**30,
       'download_seconds_max':return_reserve,'allow_existing_output_prefix':True,'allow_partial_evaluation':True,'reserved_future_bytes':4*2**30,
       'candidate_id':candidate,'output_folder':output.relative_to(ROOT).as_posix(),'frozen_schedule':ref(schedule_path),
       'work_deadline_unix':float(os.environ['PTCG_PB2_DEADLINE'])-return_reserve,'fixed_target':target,'prior_complete_BO3':len(prior),
       'measured_replay_return_bytes_per_second':throughput,'frozen_result_count_not_extended_on_partial_stop':True,
       'actual_complete_panel_return_measurements':return_measurements,
       'isolate_incompatible_references':bool(isolation),'package_process_isolation_repair':isolation}
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    for name in ['scripts/pb2_final_native_worker.py','ptcg_lab/public_cg/metadata.json',schedule_path.relative_to(ROOT).as_posix()]:files[name]=ROOT/name
    specs=[schedule['policies'][candidate],*[r['policy'] for r in schedule['opponents'].values()]]
    for spec in specs:
        for f in (ROOT/spec['path']).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':files[f.relative_to(ROOT).as_posix()]=f
    for f in prior:files[f.relative_to(ROOT).as_posix()]=f
    if (output/'series.jsonl').exists():files[(output/'series.jsonl').relative_to(ROOT).as_posix()]=output/'series.jsonl'
    cache_sources=[];inventories=[]
    for source_id in ['20261111T120021Z_pb2-opponent-bc-science-003_54168f',
                      read_json(ROOT/ph['PPO_arm_difference_acceptance']['D']['path'])['actual_GPU_source_run_id']]:
        path=ROOT/'runs'/source_id/'remote-training-manifest.json';manifest=read_json(path)
        cache_sources.append({'run_id':source_id,'file_map':manifest['file_map']});inventories.append(ref(path))
    if candidate=='D' and ph.get('original_C_archive_returned'):
        source_ref=ph['original_C_archive_returned'];assert sha256(ROOT/source_ref['path'])==source_ref['sha256']
        accepted_C=read_json(ROOT/source_ref['path']);assert accepted_C['complete'] and accepted_C['candidate_id']=='C'
        path=ROOT/'runs'/accepted_C['source_run_id']/'SOURCE_INPUTS.json'
        # Every C input already exists at this immutable control path. The
        # generic setup verifies each exact SHA before linking the same bytes.
        cache_sources.append({'run_id':accepted_C['source_run_id'],'file_map':read_json(path)['files']})
        inventories.append(ref(path))
    p['static_cache_inventory_references']=inventories
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,
                   'scripts/pb2_final_native_worker.py',[output.relative_to(ROOT).as_posix()],cache_sources)
    print({'candidate':candidate,'complete':result['complete'],'actual_BO3':result['series_returned'],'fixed_target':target,'new_optimizer_steps':0},flush=True)


if __name__=='__main__':main()
