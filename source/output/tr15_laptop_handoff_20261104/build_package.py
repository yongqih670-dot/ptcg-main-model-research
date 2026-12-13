"""Build an isolated, private TR15 handoff. Never edits project inputs."""
from pathlib import Path
import ast
import gzip
import hashlib
import json
import shutil
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
PACK = OUT / 'PTCG_TR15_Laptop_AB'
PUB = ROOT / 'exports/github-tr15-sync-20261104/repository'
RUN_ID = '20261102T040541Z_tr15-selfplay-segment-002_a76406'
RUN = ROOT / 'runs' / RUN_ID
POST = RUN / 'postflight' / RUN_ID
PACK.mkdir(exist_ok=True)
provenance = []

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(2**20), b''): h.update(block)
    return h.hexdigest()

def write(rel, value):
    p = PACK / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def copy(src, rel):
    src = Path(src); dst = PACK / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    provenance.append({'source': src.relative_to(ROOT).as_posix(), 'package_path': rel,
                       'bytes': dst.stat().st_size, 'sha256': digest(dst)})

def tree(src, rel, allowed=None):
    src = Path(src)
    for p in sorted(src.rglob('*')):
        if not p.is_file() or any(x in p.parts for x in ('.git','__pycache__','.pytest_cache')): continue
        if p.suffix in ('.pyc','.pyo'): continue
        if allowed and not allowed(p): continue
        copy(p, f'{rel}/{p.relative_to(src).as_posix()}')

# Publicly sanitized code is a separate, frozen implementation, not live code.
tree(PUB/'research/training_snapshots/TR15', 'source/tr15')
copy(PUB/'manifests/tr14-tr15-publication.json', 'evidence/publication-source-map.json')
copy(PUB/'evidence/TR15/accepted-source-hashes.json', 'evidence/accepted-source-hashes.json')
with zipfile.ZipFile(OUT/'teacher_94147fb_source.zip') as z:
    for info in z.infolist():
        if info.is_dir(): continue
        rel = Path(info.filename)
        if rel.is_absolute() or '..' in rel.parts: raise ValueError('Unsafe archive member')
        p = PACK/'source/teacher_94147fb'/rel
        p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(z.read(info))
copy(OUT/'teacher_changes.patch', 'source/teacher_changes_7bddfb2_to_94147fb.patch')
write('source/TEACHER_PROVENANCE.json', {
    'commit':'94147fb4b1f2779fdba2fb31220d14d01f023c86',
    'branch':'codex/history-zone-gru','diff_base':'7bddfb2',
    'export_method':'git archive of immutable commit; read-only remote access',
    'source_archive_sha256':digest(OUT/'teacher_94147fb_source.zip'),
    'merged_into_TR15':False,'teacher_tests_rerun_during_packaging':False})

# Actual actor bundles and the predefined development panel; never include holdout.
agent_names = ['public/ppo','public/lucario','public/alakazam','public/archaludon','frozen/ppo-zero-anchor',
               'learned/tr15-volume-100000-endpoint','learned/tr01-ppo',
               'learned/tr02-ppo','learned/tr03-ppo','learned/tr09-epochs4-hdd2']
for name in agent_names: tree(ROOT/'agents'/name, 'workspace/agents/'+name)
copy(ROOT/'data/competition/EN_Card_Data_R2_full.csv', 'workspace/data/competition/EN_Card_Data_R2_full.csv')
cabt=ROOT/'.venv/Lib/site-packages/kaggle_environments/envs/cabt'
tree(cabt,'vendor/cabt',lambda p: 'visualizer' not in p.parts and p.name not in ('libcg-arm64.so','libcg.dylib'))
license_root=ROOT/'.venv/Lib/site-packages/kaggle_environments-1.33.2.dist-info'
for p in license_root.rglob('*'):
    if p.is_file() and ('LICENSE' in p.name.upper() or 'NOTICE' in p.name.upper()):
        copy(p,'vendor/kaggle-environments-license/'+p.relative_to(license_root).as_posix())
env=read(ROOT/'research/environment/manifest.json')
write('environment/original-runtime-reference.json', {
    'historical_reference_only':True,'python_version':env['python_version'],
    'packages':env['packages'],
    'files':{k:{'sha256':v['sha256'],'historical_basename':Path(v['path']).name} for k,v in env['files'].items()},
    'note':'Bundled CABT files require a new local absolute-path manifest. Original manifest hash is not portable authorization.'})
copy(ROOT/'research/environment/requirements-cabt.lock','environment/requirements-original-reference.lock')

# Closed-stage evidence: results and complete BO3 outcome rows, not raw trajectories.
for name in ['TR15-result.json','TR15_ANALYSIS.md','TR15-training-frozen.json',
             'TR15_PROTOCOL.json','TR15_EVALUATION_FROZEN.json','TR14-result.json','TR14_ANALYSIS.md']:
    p=PUB/'research/autonomy'/name
    if not p.is_file(): p=ROOT/'research/autonomy'/name
    copy(p,'evidence/research/autonomy/'+name)
for stage in ['TR14','TR15']:
    tree(PUB/'evidence'/stage,'evidence/evidence/'+stage)
    copy(PUB/'configs'/stage/'statistics.json','evidence/configs/'+stage+'/statistics.json')
tree(PUB/'evidence/TR13','evidence/evidence/TR13')  # TR14's fixed parent outcomes.
copy(PUB/'tools/verify_tr14_tr15_results.py','evidence/tools/verify_tr14_tr15_results.py')
copy(PUB/'ptcg_lab/volume_statistics.py','evidence/ptcg_lab/volume_statistics.py')
copy(POST/'metrics.json','evidence/original-TR15-endpoint-acceptance.json')
copy(RUN/'remote-results/recovery-v2.json','evidence/original-recovery-v2-index.json')

# Select only the latest checkpoint's complete immutable reference closure.
proof=read(POST/'metrics.json'); point=proof['latest_point']
catalog=read(POST/'verified-archive-catalog.json')
by_hash={x['sha256']:x for x in catalog['objects']}
refs=[point['model']['object'],point['tail'],point['manifest'],*point['references']]
records=[];seen={}
for ref in refs:
    if ref['sha256'] in seen:
        assert seen[ref['sha256']]['bytes']==ref['bytes'];continue
    seen[ref['sha256']]=ref
    row=by_hash[ref['sha256']];ack=row['ack']
    assert (ack['sha256'],ack['bytes'])==(ref['sha256'],ref['bytes'])
    src=ROOT/row['archive_root']/ack['archive_relative']
    assert digest(src)==ack['storage']['sha256'],src
    h=hashlib.sha256();size=0
    with gzip.open(src,'rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''): h.update(chunk);size+=len(chunk)
    assert (h.hexdigest(),size)==(ref['sha256'],ref['bytes']),src
    target='recovery/blobs/'+ref['sha256']+'.gz'
    copy(src,target)
    records.append({'object_path':ref['path'],'sha256':ref['sha256'],'bytes':ref['bytes'],
                    'package_path':target,'encoded_sha256':ack['storage']['sha256'],
                    'encoded_bytes':src.stat().st_size,'original_archive_ack':ack})
index=read(RUN/'remote-results/recovery-v2.json')
assert index['points'][-1]==point
write('recovery/latest-point-index.json',{**index,'points':[point]})
write('recovery/closure.json',{
    'source_run_id':RUN_ID,'baseline_version':54,'actual_unique_decisions':407152,
    'legacy_consumed_decisions_not_unique':416469,'pending_decisions':0,
    'scope':'latest immutable checkpoint only, complete referenced object closure; not all run archives',
    'recovery_index':'recovery/latest-point-index.json','objects':records,
    'raw_bytes':sum(r['bytes'] for r in records),'encoded_bytes':sum(r['encoded_bytes'] for r in records),
    'raw_and_encoded_hashes_reverified_during_packaging':True})
league=read(RUN/'remote-results/league.json')
pool=league['snapshots'][-9:-1]
assert [e['version'] for e in pool]==list(range(46,54))
for entry in pool: assert entry['sha256'] in seen
write('configs/history_pool_initial.json',{
    'role':'training_only','policy':'uniform among latest 8 noncurrent snapshots; roll forward only after full PPO commit',
    'snapshot_versions':[e['version'] for e in pool],
    'members':[{**e,'package_blob':'recovery/blobs/'+e['sha256']+'.gz'} for e in pool],
    'current_parent_version':54,'all_archived_snapshots_preserved_in_closure':len(league['snapshots'])})

base=read(ROOT/'research/autonomy/TR15-training-frozen.json')
common={
    'schema':'TR15_laptop_AB_proposal_v1','executable':False,'status':'DRAFT_FOR_TARGET_MACHINE_ASSESSMENT',
    'base_version':54,'base_actual_unique_decisions':407152,
    'base_bundle':'workspace/agents/learned/tr15-volume-100000-endpoint',
    'base_model_sha256':'e61d79daaec46e8f9ec17708ff57347b9e1c80772f646b360bf7252f541446f3',
    'model_extensions':None,'value_head_initialization':'preserve TR15 in both arms',
    'initialization_mode':'UNDECIDED: matched full-state fork or matched weights+fresh-Adam new experiment',
    'cross_backend_RNG':'CUDA state retained as evidence; cannot claim bitwise CUDA-to-AMD/CPU resume',
    'ppo':base['ppo'],'precision':'FP32, no AMP; retain FP64 conditional categorical probabilities',
    'workers_initial':1,'training_seed_proposed':230101,
    'requested_new_effective_unique_decisions':None,'suggested_after_benchmark':100000,
    'allowed_planning_alternative_before_freeze':50000,'compute_budget_hours':None,'attempt_limit':None,
    'checkpoint_interval_seconds_proposed':800,'minimum_two_verified_recovery_points':True,
    'history_window':8,'history_startup':'latest_frozen_learner',
    'opponent_action_mode':'greedy','opponent_fixed_for_whole_BO3':True,
    'refresh_only_after_full_PPO_commit':True,
    'end_rule':'one fixed additional effective unique first-epoch-success coverage endpoint; record whole-update overshoot',
    'no_model_selection_from_intermediate_checkpoints':True,
    'do_not_execute_original_server_scripts_or_reuse_original_tickets':True}
for arm,w in [('A',0.0),('B',0.2)]:
    write(f'configs/arm_{arm}_proposal.json',{**common,'arm':arm,'league':{
        'weights':{'fixed_diverse':0.0,'historical_learner':w,'latest_frozen_learner':1-w,'weakness_training_opponents':0.0},
        'history_window':8,'history_startup':'latest_frozen_learner','initial_pool':'configs/history_pool_initial.json'}})
write('configs/evaluation_proposal.json',{
    'executable':False,'status':'FREEZE_AFTER_RESOURCE_MEASUREMENT_BEFORE_SCIENTIFIC_TRAINING',
    'unit':'complete BO3','score':'win=1, draw=0.5, loss=0; report errors separately and count as losses',
    'primary_contrast':'B minus A, fresh same-protocol endpoint evaluation',
    'primary_reference':'workspace/agents/public/ppo','proposed_BO3_per_arm':1600,
    'candidate_seats_per_arm':[800,800],
    'development_panel':['public/lucario','public/alakazam','public/archaludon','public/ppo',
                          'learned/tr01-ppo','learned/tr02-ppo','learned/tr03-ppo','learned/tr09-epochs4-hdd2'],
    'development_proposed_BO3_per_opponent_per_arm':100,'development_weights':[0.125]*8,
    'reliability_proposed_BO3_per_arm':50,
    'bootstrap_unit':'complete BO3, unpaired; stratify by opponent and seat',
    'bootstrap_resamples':20000,'bootstrap_seed':2026110401,
    'proposed_positive_signal_gate':{'gain_at_least':0.05,'ci95_lower_above':0},
    'native_seed_control_verified':False,'paired_reproducibility_claim':False,
    'panel_is_development_and_overlaps_inherited_training':True,'general_strength_or_promotion_claim':False,
    'no_optional_stopping_or_posthoc_sample_growth':True,
    'seed_repetitions':'one training seed is exploratory; freeze multi-seed follow-up separately, report all seeds'})
write('configs/target_machine_reference.json',{
    'source':'user supplied another laptop, not measured by packaging computer',
    'cpu':'AMD Ryzen AI 9 H 365','physical_cores':10,'logical_threads':20,
    'memory_GiB_visible':31.29,'gpu':'Radeon 880M integrated; no discrete GPU',
    'shared_memory':True,'OS':'Windows 11 Home 25H2, build 26200.7623',
    'D_free_GiB_snapshot':565.3,'C_free_GiB_snapshot':112.8,
    'runtime_measurements_required':True,'original_NVIDIA_acceptance_transferable':False})
write('provenance/input-copies.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
    'source_project_inputs_modified':False,'files':provenance})
print(json.dumps({'package':str(PACK),'copied_files':len(provenance),
                  'recovery_objects':len(records),'recovery_gzip_MiB':sum(r['encoded_bytes'] for r in records)/2**20},ensure_ascii=False))
