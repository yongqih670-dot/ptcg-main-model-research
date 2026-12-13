from pathlib import Path
import datetime,shutil,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
state=read_json(R/'research/autonomy/state.json');phase=state['forward_phases']['TR15']
if state.get('active_job') or state.get('active_run_id') or (D/'executor.lock').exists():raise RuntimeError('Not idle')
failed=R/'runs/20261101T145445Z_tr15-native-v41-selfplay-difference_bb4c1e'
assert read_json(failed/'attempts.json')[-1]['status']=='failed' and not (failed/'remote-job.json').exists()
error=(failed/'stderr-01.log').read_text(encoding='utf-8');assert "No module named 'psutil'" in error
repair=D/'repairs/001-native-process-identity';repair.mkdir(parents=True)
for name in ['executor-source-manifest.json','framework-v3-native-manifest.json','native-template.json',
             'finite-controller.log','executor-progress.json','FINITE_LAUNCH_RECEIPT.json','executor-CPU-accounting.json']:
    p=D/name
    if p.exists():shutil.copyfile(p,repair/name)
manifest=read_json(D/'framework-v3-native-manifest.json');cfg=read_json(D/'native-template.json')
files=trial_source_files(R,R,cfg)
manifest.update(at=utcnow(),runtime_sources={name:sha256(R/name) for name in sorted(files)},
    prior_native_manifest={'path':(repair/'framework-v3-native-manifest.json').relative_to(R).as_posix(),'sha256':sha256(repair/'framework-v3-native-manifest.json')})
atomic_json(D/'framework-v3-native-manifest.json',manifest)
cfg['framework_v3_manifest']['sha256']=sha256(D/'framework-v3-native-manifest.json');atomic_json(D/'native-template.json',cfg)
diagnosis={'at':utcnow(),'sequence':1,'failed_run_id':failed.name,'failure':'Local controller exit identity hook imported psutil unavailable in the project GPU controller environment.',
    'remote_service_created':False,'scientific_updates':0,'mitigation':'Use native GetProcessTimes identity instead; GPU-controller environment smoke test passed.',
    'changed_runtime_sources':['ptcg_lab/tr15_framework.py'],'model_optimizer_RNG_and_parent_inputs_unchanged':True,
    'reuse_latest_parent_audit':phase['latest_full_state_audit'],'all_failure_charges_attempts_and_raws_preserved':True,
    'new_attempt_uses_remaining_registered_engineering_raw_allowance':True}
atomic_json(repair/'DIAGNOSIS.json',diagnosis)
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
phase['framework_startup_repair']={'sequence':1,'reference':ref(repair/'DIAGNOSIS.json')}
phase['remote_configuration_template']=ref(D/'native-template.json')
start=datetime.datetime.fromisoformat(read_json(repair/'executor-CPU-accounting.json')['at'])
seconds=max(0,(datetime.datetime.now(datetime.timezone.utc)-start).total_seconds())
state['budget_used']['cpu_job_wall_hours']+=seconds/3600
atomic_json(repair/'repair-preparation-CPU-accounting.json',{'at':utcnow(),'CPU_seconds':seconds,'charged_once':True,
    'method':'idle repair preparation wall since prior finite controller accounting; no controlled jobs overlapped'})
state['updated_at']=utcnow();atomic_json(R/'research/autonomy/state.json',state)
for name in ['finite-controller.log','FINITE_LAUNCH_RECEIPT.json']:
    p=D/name
    if p.exists():
        assert p.resolve().is_relative_to(D.resolve())
        p.unlink()  # exact file copied byte-for-byte above, no recursive removal
sources=read_json(repair/'executor-source-manifest.json');sources.update(at=utcnow())
sources['files']={name:sha256(R/name) for name in sources['files']}
atomic_json(D/'executor-source-manifest.json',sources)
print({'diagnosed':True,'phase_engineering_raws_used':len(phase['engineering_run_ids']),'raw_limit':phase['raw_limits']['engineering_run_ids']})
