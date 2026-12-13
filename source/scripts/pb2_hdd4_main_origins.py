"""Prepare equal C/D origins while reusing the sealed, completed main BC."""
from pathlib import Path
import argparse,os,shutil,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from ptcg_lab.pb1_data_contract import deck_digest
from pb2_hdd4_artifact_job import execute


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    s=read_json(ROOT/'research/autonomy/state.json');phase=s['forward_phases']['PB2']
    assert phase['HDD4_migration']['status']=='complete' and phase['arms']['OPPONENT_BC']['training_finished']
    native=read_json(ROOT/'research/autonomy/activations/PB2-coverage-20261111/native-development-v1/metrics.json')
    assert native['complete'] and native['series_returned']==360
    assert 'C' not in phase['arms'] and 'D' not in phase['arms'] and not phase['scientific_training_admitted']
    base=Path('research/autonomy/activations/PB2-coverage-20261111')
    support_path=base/'SHARED_PUBLIC_SUPPORT.json';support=read_json(ROOT/support_path)
    original=s['forward_phases']['PB1']['arms']['BC'];seal=read_json(ROOT/original['latest_state_seal']['path'])
    assert original['training_finished'] and seal['complete'] and seal['actual_complete_training_BO3']==960 and seal['actual_optimizer_steps']==830
    assert sha256(ROOT/original['latest_state_seal']['path'])==original['latest_state_seal']['sha256']
    old_config=read_json(ROOT/'runs'/original['latest_scientific_source']/'config.json');old_training=read_json(ROOT/old_config['training_config_template'])
    assert old_training['parent_model_sha256']==support['source_model_sha256']=='da4c31de80f8d75907ac53fd0f0000d7fc002a655953871b64b6b6be59d9a3fb'
    bundle=ROOT/support['target_bundle'];own=deck_digest(list(map(int,(bundle/'deck.csv').read_text().split())))
    assert own==deck_digest(list(map(int,(ROOT/original['exported_endpoint']['bundle_path']/'deck.csv').read_text().split())))
    protocol=read_json(ROOT/phase['frozen_science_protocol']['path'])
    folder=base/'main-origins-inherited-20261113';bc_bundle=Path('agents/learned/pb2-main-bc-inherited-public-v1')
    assert not (ROOT/folder).exists() and not (ROOT/bc_bundle).exists()
    lease=read_json(ROOT/'runs'/original['latest_scientific_source']/'remote-job.json')
    source={'run_id':original['latest_scientific_source'],'lease_epoch':lease['lease_epoch'],**original['latest_source_v2'],
            'full_state_semantic_sha256':seal['full_state_semantic_sha256'],'original_scientific_seal':original['latest_state_seal'],
            'actual_complete_training_BO3':960,'actual_positive_optimizer_steps':830,'original_full_actor_BC_settings':old_training['bc']}
    p={'project_root':ACTIVE,'project_id':PROJECT,'support':{'path':support_path.as_posix(),'sha256':sha256(ROOT/support_path)},
       'common_original_parent_sha256':support['source_model_sha256'],'old_completed_BC':source,'artifact_folder':folder.as_posix(),
       'BC_bundle':bc_bundle.as_posix(),'PPO_seed':2026111102,'ppo':protocol['ppo'],'model_extensions':{'zone_readout':True,'memory_size':128,'heads':4},
       'own_deck_sha256':own,'new_optimizer_steps_authorized':0,'main_scientific_training_still_held':True}
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    for name in ['scripts/pb2_inherited_bc_origins_worker.py','ptcg_lab/public_cg/metadata.json',support_path.as_posix()]:files[name]=ROOT/name
    for f in bundle.rglob('*'):
        if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':files[f.relative_to(ROOT).as_posix()]=f
    report=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),p,files,
                   'scripts/pb2_inherited_bc_origins_worker.py',[folder.as_posix(),bc_bundle.as_posix()])
    for row in report['outputs'].values():assert sha256(ROOT/row['path'])==row['sha256'] and (ROOT/row['path']).stat().st_size==row['bytes']
    assert sha256(ROOT/bc_bundle/'model.pt')==report['BC_model_sha256']
    shutil.copytree(bundle,ROOT/bc_bundle,dirs_exist_ok=True,copy_function=os.link,ignore=shutil.ignore_patterns('model.pt','spec.json','__pycache__','*.pyc'))
    print({'complete':True,'inherited_BC_BO3':960,'inherited_BC_steps':830,'new_BC_steps':0,'fresh_C_D_PPO_origin_credit':0,'BC_model':report['BC_model_sha256']},flush=True)


if __name__=='__main__':main()
