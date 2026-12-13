"""Freeze new phase runtime/configuration; no training is launched here."""
from pathlib import Path
import ast,copy,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr15_scope import AUTH
from ptcg_lab.tr15_framework import SWITCHES
from ptcg_lab.server_trial import trial_source_files
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'

# Forward-only clone of the proven finite coordinator; preserve historical script.
s=(R/'scripts/execute_TR14.py').read_text(encoding='utf-8')
s=s.replace('TR14','TR15').replace('tr14','tr15').replace('tr13-volume-100000-endpoint','tr14-volume-100000-endpoint')
s=s[:s.index('def main():')]
s=s.replace("'research/autonomy/TR15-native-GPU-acceptance.config.json'", "'research/autonomy/activations/TR15-selfplay-100000-20261101/native-template.json'")
s=s.replace("    return config\n", "    from ptcg_lab.tr15_framework import validate_manifest_local\n    config['framework_v3_native_acceptance']=phase.get('framework_v3_native_acceptance')\n    config['TR15_native_acceptance']=False\n    validate_manifest_local(ROOT,config)\n    return config\n")
s=s.replace('Only +100000 effective unique first-epoch decisions from complete v28 state; fixed endpoint306957.',
            'Latest frozen self refreshed only after full PPO commits; add100000 effective unique from v41 to407037; unchanged PPO/precision.')
s=s.replace("proof['new_PPO_updates']", "proof['new_PPO_updates']")
s=s.replace("parent_source", "parent_source")
(R/'scripts/execute_TR15.py').write_text(s,encoding='utf-8',newline='\n')

source=R/'runs/20261031T111127Z_tr14-volume-segment-001_e112d1'
cfg=read_json(source/'config.json')
cfg.update(forward_phase='TR15',TR15_authorization=AUTH,hypothesis_id='TR15',budget_hypothesis_id='TR15',check_variant='tr15_native',
    training_config_template='research/autonomy/TR15-training-frozen.json',training_config_template_sha256=sha256(R/'research/autonomy/TR15-training-frozen.json'),
    engineering_only=True,parent_acceptance_only=False,TR15_native_acceptance=True,training_wall_seconds=5400,maximum_attempts=1,
    source_run_id=source.name,evaluation_protocol={'path':'research/autonomy/TR15_EVALUATION_FROZEN.json','sha256':sha256(R/'research/autonomy/TR15_EVALUATION_FROZEN.json')},
    GPU_cursor_difference_required=False,require_exact_restored_GPU_state=True,
    primary_change='Disposable actual new-framework native/selfplay/GPU positive-step interruption differences; scientific credit zero.',
    success_criteria='Bounded actual native/frozen-self tests, exact complete CUDA saved state and bounded continuation; two cold points and full archive ACKs.')
cfg.pop('TR14_authorization',None);cfg.pop('acceptance_reuse',None);cfg.pop('acceptance_identity',None)
proof=read_json(R/'runs/20261031T165529Z_tr14-segment-001-archive_eeb178/metrics.json')
lease=read_json(source/'remote-job.json')
cfg.update(source_v2={'index_sha256':proof['source_v2_index_sha256'],'point':proof['latest_point']},source_point=proof['latest_point'],
    source_state_audit={'path':'runs/20261031T165529Z_tr14-segment-001-archive_eeb178/metrics.json','sha256':sha256(R/'runs/20261031T165529Z_tr14-segment-001-archive_eeb178/metrics.json')},
    existing_restore_source={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
          'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],'cursor':proof['latest_point']['cursor']},
    source_remote_evidence={n:sha256(source/'remote-results'/n) for n in ['recovery-v2.json','payload-config.json','league.json','framework-v2-cold-recovery.json']},
    source_evidence={n:sha256(source/n) for n in ['metrics.json','attempts.json','remote-training-manifest.json','remote-job.json','remote-terminal.json'] if (source/n).exists()},
    source_inflight=None,complete_postcheckpoint_tail=None,reserved_future_bytes=2*2**30)
zero='20261030T052022Z_tr13-native-v15-capacity-sharing_cde8f0';numeric=cfg['numeric_reference']
cfg['retained_numeric_reference']={'path':f"jobs/{zero}/stage/{numeric['sha256']}.blob",'sha256':numeric['sha256'],'bytes':numeric['bytes']}
cat=read_json(R/'runs/20261031T165529Z_tr14-segment-001-archive_eeb178/verified-archive-catalog.json')
cfg['local_archive_sources']=cat['objects']
capacity=read_json(D/'readonly-capacity.json')
choices=[]
for text in capacity['server']['GPU']:
    i,uuid,used,free,total,util=map(str.strip,text.split(','));i=int(i)
    if i in (4,5,6,7) and float(free)>=6144:choices.append((float(free),i,uuid))
if not choices:raise RuntimeError('No authorized card has measured minimum capacity')
_,cfg['gpu_index'],cfg['gpu_uuid']=max(choices)
cfg['gpu_preflight_evidence']={'path':(D/'readonly-capacity.json').relative_to(R).as_posix(),'sha256':sha256(D/'readonly-capacity.json')}
cfg['gpu_selection_at_start']='Prefer empty authorized card, otherwise measured capacity; actual service admission rechecks identity and remaining resources.'
files=trial_source_files(R,R,cfg)
manifest={'schema':1,'at':utcnow(),'authority':AUTH,'delivery':{'path':'research/framework_optimization/v3_tr13/DELIVERY.json',
    'sha256':sha256(R/'research/framework_optimization/v3_tr13/DELIVERY.json')},'optimizations':SWITCHES,
    'runtime_sources':{name:sha256(R/name) for name in sorted(files)},'GPU_native_acceptance':'required_before_science',
    'AMP_enabled':False,'scientific_parent_unique':307037,'absolute_unique_target':407037,
    'no_capacity_transaction_enablement':True}
atomic_json(D/'framework-v3-native-manifest.json',manifest)
cfg['framework_v3_manifest']={'path':(D/'framework-v3-native-manifest.json').relative_to(R).as_posix(),'sha256':sha256(D/'framework-v3-native-manifest.json')}
atomic_json(D/'native-template.json',cfg)
old=read_json(R/'research/autonomy/state.json')['forward_phases']['TR14']['acceptance_reuse']['document']
atomic_json(D/'parent-format-reference.json',{'model_format_sha256':old['model_format_sha256'],'old_certificate':read_json(R/'research/autonomy/state.json')['forward_phases']['TR14']['acceptance_reuse']['reference']})
print({'runtime_files':len(files),'unencoded_bytes':sum(map(len,files.values())),'selected_GPU':cfg['gpu_index'],'manifest_SHA256':cfg['framework_v3_manifest']['sha256']})
