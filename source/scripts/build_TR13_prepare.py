"""Derive only the reviewed state-staging logic; all new authority is separate."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

HEADER='''"""Stage exact TR12-v15 full state for the independent authorized TR13 phase."""
import copy
import os
from pathlib import Path
import time
from .io import read_json,atomic_json,sha256,utcnow
from .ppo_accounting import ACCOUNTING,checkpoint_decisions
from .tr13_scope import AUTH,BASE,TARGET,validate as validate_phase
PARENT='historical-parent-never-reopened'
PARENT_CP=None

def validate_training(training,previous):
    if training.get('hypothesis_id')!='TR13' or training.get('target_decisions')!=TARGET or training.get('decision_milestones')!=[TARGET]:
        raise ValueError('Only the directly authorized 100k endpoint is permitted')
    ignored={'hypothesis_id','target_decisions','decision_milestones','primary_change','success_criteria'}
    if {k:v for k,v in training.items() if k not in ignored}!={k:v for k,v in previous.items() if k not in ignored}:
        raise ValueError('TR13 cannot alter inherited PPO, opponent, seed or actor settings')

def validate_local(root,config,deadline=None,current_run_id=None,state=None):
    root=Path(root).resolve();state=state or read_json(root/'research/autonomy/state.json')
    phase=validate_phase(root,config,state)
    if config['source_run_id']!=phase['latest_full_state_source']:
        raise ValueError('TR13 must continue its latest verified complete state')
    if config['job_kind']!='remote_train_ppo' or config['check_variant']!='tr13_native':
        raise ValueError('TR13 scientific route differs')
    if config['server_project_root']!='/srv/storage2/project_user/ptcg-hybrid-v3':
        raise ValueError('TR13 writable root differs')
    maximum=5400 if config['engineering_only'] else 28800
    if config['training_wall_seconds']>maximum:raise ValueError('TR13 raw execution window differs')
    if deadline is not None and not 0<deadline-time.time()<=86400.5:
        raise ValueError('TR13 hard safety window differs')
    source=root/'runs'/config['source_run_id']
    from .remote_lease import validate_no_unreconciled_remote
    validate_no_unreconciled_remote(root,{'remote_job':read_json(source/'remote-job.json')})
    for name,digest in config['source_evidence'].items():
        if sha256(source/name)!=digest:raise ValueError('Immutable parent terminal evidence changed')
    proof=config['source_state_audit']
    if sha256(root/proof['path'])!=proof['sha256']:raise ValueError('Parent full-state audit changed')
    numeric=config['numeric_reference'];path=root/numeric['path']
    if sha256(path)!=numeric['sha256'] or path.stat().st_size!=numeric['bytes']:
        raise ValueError('Exact current model numerical reference changed')
    if sha256(root/config['training_config_template'])!=config['training_config_template_sha256']:
        raise ValueError('TR13 frozen training config changed')
    validate_training(read_json(root/config['training_config_template']),read_json(source/'remote-training-manifest.json')['training_config'])
    from .framework_v2_checkpoint_cadence import load_profile
    if config['framework_v2_checkpoint_cadence']!=load_profile(root):raise ValueError('TR13 checkpoint profile differs')

'''

def main():
    if (ROOT/'ptcg_lab/tr13_prepare.py').exists():raise FileExistsError('One-time generator; preserve reviewed live staging module.')
    original=(ROOT/'ptcg_lab/volume_extension.py').read_text(encoding='utf-8')
    code=original[original.index('def prepare('):]
    replacements={
        'from .volume_scope import validate_remote':'from .tr13_scope import validate_remote',
        "manifest['TR12_runtime_scope']":"manifest['TR13_runtime_scope']",
        "previous['training_config']['hypothesis_id']!='TR12'":"previous['training_config']['hypothesis_id'] not in ('TR12','TR13')",
        'checkpoint_interval_seconds=600':'checkpoint_interval_seconds=740',
        'continuous_parent_PPO_updates=8':'continuous_parent_PPO_updates=15',
        "'hypothesis_id':'TR12'":"'hypothesis_id':'TR13'",
    }
    for a,b in replacements.items():
        if a not in code:raise ValueError(a)
        code=code.replace(a,b)
    anchor="    atomic_json(job/'payload-config.json',config)"
    code=code.replace(anchor,"""    config['framework_v2_checkpoint_cadence']=manifest['framework_v2_checkpoint_cadence']
    config['decision_milestones']=[]  # endpoint package is produced after full two-point acceptance
    config['retire_consumed_with_second_checkpoint']=True
    readonly=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
    config['readonly_retained_bytes']=sum(p.lstat().st_size for p in readonly.rglob('*') if p.is_file()) if readonly.exists() else 0
"""+anchor)
    (ROOT/'ptcg_lab/tr13_prepare.py').write_text(HEADER+code,encoding='utf-8')
    print('Created separately scoped TR13 staging module.')

if __name__=='__main__':main()
