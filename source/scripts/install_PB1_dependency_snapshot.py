"""Future PB1 snapshots bind all executed code and only referenced agents."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def main():
    state=read_json(ROOT/'research/autonomy/state.json')
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Idle only')
    path=ROOT/'scripts/run_experiment.py';text=path.read_text(encoding='utf-8')
    old="    directories=('ptcg_lab','scripts','tests') if maintenance else ('ptcg_lab','scripts','tests','agents')\n    for directory in directories:"
    new="""    PB1_inputs=(config.get('forward_phase')=='PB1' and config.get('job_kind') in ('remote_train_ppo','evaluation'))
    directories=('ptcg_lab','scripts','tests') if maintenance or PB1_inputs else ('ptcg_lab','scripts','tests','agents')
    if PB1_inputs:
        used=set()
        if config.get('job_kind')=='evaluation':
            for cell in config['matchups']:
                for side in ('candidate','reference'):used.add(cell[side]['path'])
        else:
            training=read_json(ROOT/config['training_config_template'])
            if sha256(ROOT/config['training_config_template'])!=config['training_config_template_sha256']:
                raise ValueError('PB1 frozen training input changed')
            used.add(training['bundle_path'])
            used.update(spec['path'] for spec in training['league']['fixed_opponents'])
        for relative in sorted(used):
            folder=(ROOT/relative).resolve()
            if not folder.is_relative_to((ROOT/'agents').resolve()) or folder.is_symlink():
                raise ValueError('PB1 referenced agent escaped its admitted source root')
            shutil.copytree(folder,destination/relative,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        atomic_json(run/'source-snapshot-scope.json',{'complete_executed_controller_code_snapshot':True,
            'directories':list(directories),'full_referenced_agent_folders':sorted(used),
            'all_referenced_model_deck_code_and_data_bytes_copied':True,
            'all_old_snapshots_and_archives_untouched':True,'PB1_forward_only':True})
    for directory in directories:"""
    if text.count(old)!=1:raise ValueError('Unexpected snapshot site')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/dependency-snapshot-forward'
    folder.mkdir(exist_ok=False);(folder/'run_experiment.before.py').write_bytes(path.read_bytes())
    path.write_text(text.replace(old,new,1),encoding='utf-8')
    atomic_json(folder/'INSTALLED.json',{'at':utcnow(),'complete':True,'before_sha256':sha256(folder/'run_experiment.before.py'),
        'after_sha256':sha256(path),'full_code_scripts_tests_and_used_agent_dependency_bytes':True,
        'old_data_snapshots_and_scientific_sources_unchanged':True,'GPU_runtime_manifest_unchanged':True})
    print({'PB1_forward_snapshot_closure_installed':True,'old_archives_untouched':True})


if __name__=='__main__':main()
