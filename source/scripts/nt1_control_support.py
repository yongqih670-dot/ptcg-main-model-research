"""Finite NT1 case construction; sole chat controller must call between jobs."""
import copy,hashlib,json
from pathlib import Path
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.nt1_scope import AUTH

def reference(root,path):
 path=Path(path)
 return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}

def register(root,config,path,purpose):
 root=Path(root);path=Path(path)
 if path.exists() and read_json(path)!=config:raise ValueError('Immutable registered configuration cannot be replaced')
 atomic_json(path,config)
 registry_path=root/'research/autonomy/NT1-approved-configurations.json';registry=read_json(registry_path)
 if registry['authority']!=AUTH:raise ValueError('NT1 registry authority differs')
 digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 registry['configs'][digest]={'path':path.relative_to(root).as_posix(),'purpose':purpose,'registered_at':utcnow()}
 atomic_json(registry_path,registry)
 return path

def freeze_runtime_candidate(root):
 root=Path(root);state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Freeze only between fully reconciled jobs')
 from ptcg_lab.nt1_server import trial_source_files
 from ptcg_lab.nt1_framework import SWITCHES
 files=trial_source_files(root,root,{'forward_phase':'NT1','check_variant':'nt1_native'})
 bound={'schema':1,'authority':AUTH,'optimizations':SWITCHES,'stage':'NT1',
  'runtime_sources':{k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
  'teacher_commit':'94147fb4b1f2779fdba2fb31220d14d01f023c86','status':'engineering_candidate_not_scientific_acceptance'}
 source_id=hashlib.sha256(json.dumps(bound,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:20]
 base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109';path=base/f'NT1-runtime-{source_id}.json'
 if path.exists() and read_json(path)!=bound:raise ValueError('Immutable runtime conflict')
 if not path.exists():atomic_json(path,bound)
 ref=reference(root,path)
 atomic_json(base/'GPU_CANDIDATES_PREPARED.json',{'at':utcnow(),'runtime_manifest':ref,'source_count':len(files),
  'source_bytes':sum(map(len,files.values())),'purpose':'Final full-update/interruption engineering candidate, not yet scientific admission'})
 return ref

def source(root,run_id):
 root=Path(root);run=root/'runs'/run_id
 lease=read_json(run/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
 return {'run_id':run_id,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
  'identity':lease['identity'],'lease_epoch':lease['lease_epoch']}

def archive_sources(root,run_id,*,frozen_start=False):
 root=Path(root);run=root/'runs'/run_id
 index=read_json(run/('remote-results/NT1-frozen-start-index.json' if frozen_start else 'remote-results/recovery-v2.json'))
 needed=set()
 for point in index['points']:
  needed.update(ref['sha256'] for ref in [point['model']['object'],point['tail'],point['manifest'],*point['references']])
 rows=[]
 for path in sorted((run/'online-archive'/run_id/'acks').glob('*.json')):
  ack=read_json(path)
  if ack['sha256'] in needed:
   rows.append({'storage':'gzip_ack','sha256':ack['sha256'],'archive_root':(run/'online-archive').relative_to(root).as_posix(),'ack':ack})
 if needed-{r['sha256'] for r in rows}:raise ValueError('Complete source original-byte ACK graph is still missing')
 return rows

def baseline_digest(root):
 from ptcg_lab.tensor_io import load_torch
 from ptcg_lab.framework_v2_training import semantic_digest
 p=read_json(Path(root)/'research/autonomy/state.json')['forward_phases']['NT1']
 value=load_torch(Path(root)/p['arms']['D0']['CPU_fork_candidate']['path'],map_location='cpu',weights_only=False)
 return semantic_digest(value['updates'])

def engineering_finish(root,arm,cut_run_id,sequence='001'):
 root=Path(root);state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Previous job not reconciled')
 phase=state['forward_phases']['NT1'];base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
 cut=root/'runs'/cut_run_id;cfg=read_json(cut/'config.json')
 if cfg['NT1_arm']!=arm or not cfg['engineering_only']:raise ValueError('Same-arm disposable source required')
 index=read_json(cut/'remote-results/recovery-v2.json');ref=reference(root,cut/'remote-results/recovery-v2.json')
 nextstep=read_json(cut/'remote-results/NT1-cold-next-step-comparison.json')
 if not nextstep['complete'] or nextstep['cold_next_step_max_abs']>5e-6:raise ValueError('Actual positive partial cold replay required')
 cfg=copy.deepcopy(cfg);cfg.pop('NT1_fork_input',None)
 cfg.update(NT1_engineering_case='finish_interrupt',source_run_id=cut_run_id,existing_restore_source=source(root,cut_run_id),
  source_v2={'index_sha256':ref['sha256'],'point':index['points'][-1]},
  NT1_input_capsule=cfg.get('NT1_input_capsule') or {'run_id':cut_run_id,'manifest_sha256':sha256(cut/'remote-training-manifest.json')},
  baseline_update_digest=baseline_digest(root))
 cfg['local_archive_sources']=archive_sources(root,cut_run_id)
 from ptcg_lab.phase_timing import SPEC as TIMING
 cfg['phase_timing']=TIMING
 # Runtime delivery may gain local-only postflight support; candidate is bound explicitly.
 candidate=read_json(base/'GPU_CANDIDATES_PREPARED.json');cfg['framework_v3_manifest']=candidate['runtime_manifest']
 path=base/f'configs/nt1-{arm.lower()}-native-finish-{sequence}.json'
 return register(root,cfg,path,'Complete the actual same-arm positive partial engineering update, no science')

def engineering_recheck(root,arm,source_id,sequence='001'):
 root=Path(root);state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Previous job not reconciled')
 run=root/'runs'/source_id;cfg=copy.deepcopy(read_json(run/'config.json'))
 if cfg['NT1_arm']!=arm or not cfg['engineering_only']:raise ValueError('Same-arm disposable positive source required')
 index_path=run/'remote-results/recovery-v2.json';index=read_json(index_path)
 cfg.pop('NT1_fork_input',None)
 base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
 cfg.update(NT1_engineering_case='check_cut',source_run_id=source_id,existing_restore_source=source(root,source_id),
  source_v2={'index_sha256':sha256(index_path),'point':index['points'][-1]},
  framework_v3_manifest=read_json(base/'GPU_CANDIDATES_PREPARED.json')['runtime_manifest'],
  local_archive_sources=archive_sources(root,source_id),baseline_update_digest=baseline_digest(root))
 cfg['NT1_input_capsule']=cfg.get('NT1_input_capsule') or {'run_id':source_id,'manifest_sha256':sha256(run/'remote-training-manifest.json')}
 path=base/f'configs/nt1-{arm.lower()}-partial-recheck-{sequence}.json'
 return register(root,cfg,path,'Exact latest committed positive engineering cut; repaired immutable reference replay and fresh CUDA next-step comparison')

def engineering_pending_cut(root,arm,source_id,sequence='001'):
 root=Path(root);state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Previous job not reconciled')
 run=root/'runs'/source_id;cfg=copy.deepcopy(read_json(run/'config.json'))
 if cfg['NT1_arm']!=arm or not cfg['engineering_only']:raise ValueError('Same-arm disposable pending source required')
 index_path=run/'remote-results/recovery-v2.json';index=read_json(index_path);cfg.pop('NT1_fork_input',None)
 base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
 cfg.update(NT1_engineering_case='cut',source_run_id=source_id,existing_restore_source=source(root,source_id),
  source_v2={'index_sha256':sha256(index_path),'point':index['points'][-1]},
  framework_v3_manifest=read_json(base/'GPU_CANDIDATES_PREPARED.json')['runtime_manifest'],
  local_archive_sources=archive_sources(root,source_id),baseline_update_digest=baseline_digest(root))
 cfg['NT1_input_capsule']={'run_id':source_id,'manifest_sha256':sha256(run/'remote-training-manifest.json')}
 path=base/f'configs/nt1-{arm.lower()}-pending-cut-{sequence}.json'
 return register(root,cfg,path,'Preserve and replay all complete on-policy engineering pending, then perform the exact frozen-metric GPU acceptance')

def archive_batch(root,run_ids,sequence='001',failed_source_recovery=None):
 root=Path(root);phase=read_json(root/'research/autonomy/state.json')['forward_phases']['NT1']
 cfg={'project_path':str(root),'forward_phase':'NT1','hypothesis_id':'NT1','budget_hypothesis_id':'NT1',
  'job_kind':'compact_audit','audit_variant':'nt1_runtime_cpu','workers':1,'maximum_attempts':1,'engineering_only':True,
  'NT1_authorization':AUTH,'NT1_protocol':phase['protocol'],'training_wall_seconds':1800,
  'source_run_ids':list(run_ids),'baseline_update_digest':baseline_digest(root),'failed_source_recovery':failed_source_recovery or {}}
 path=root/f'research/autonomy/activations/NT1-TR17B-tactical-20261109/configs/nt1-archive-both-arms-{sequence}.json'
 return register(root,cfg,path,'Independent actual original-byte ACK/two-point/partial cursor/full update audit')

def scientific_segment(root,arm,sequence):
 root=Path(root);state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Previous job not reconciled')
 if not phase.get('both_arm_acceptance_complete') or not phase.get('scientific_training_admitted'):raise ValueError('Both actual arm acceptances required')
 if arm=='D1' and not phase['arms']['D0'].get('training_finished'):raise ValueError('D0 must finish before D1 science')
 entry=phase['arms'][arm]
 if entry.get('training_finished'):raise ValueError('Arm science already at fixed endpoint')
 source_id=entry.get('latest_scientific_source') or entry['frozen_start']['source_run_id'];run=root/'runs'/source_id
 cfg=copy.deepcopy(read_json(run/'config.json'))
 cfg.pop('NT1_fork_input',None);cfg.pop('NT1_engineering_case',None)
 cfg.update(engineering_only=False,NT1_arm=arm,target_decisions=1039244,training_wall_seconds=28800,
  source_run_id=source_id,existing_restore_source=source(root,source_id),NT1_acceptance_bundle=phase['both_arm_acceptance'],
  baseline_update_digest=baseline_digest(root),inline_archive_postflight=True,
  framework_v3_manifest=phase['accepted_runtime_manifest'],reserved_future_bytes=16*2**30)
 cfg['NT1_lineage_parent_run_id']=phase['parent_source_run_id']
 cfg.pop('NT1_failed_source_interruption',None)
 interrupted=entry.get('failed_source_interruption')
 if interrupted and interrupted['source_run_id']==source_id:cfg['NT1_failed_source_interruption']=interrupted
 from ptcg_lab.phase_timing import SPEC as TIMING
 cfg['phase_timing']=TIMING
 if entry.get('latest_scientific_source'):
  cfg.pop('NT1_frozen_start',None)
  index_path=run/'remote-results/recovery-v2.json';index=read_json(index_path)
  cfg['source_v2']={'index_sha256':sha256(index_path),'point':index['points'][-1]}
 else:
  start=entry['frozen_start'];cfg['NT1_frozen_start']=start
  cfg['source_v2']={'index_sha256':start['index_sha256'],'point':start['point']}
 original=entry['frozen_start']['source_run_id'];original_run=root/'runs'/original
 original_config=read_json(original_run/'config.json')
 cfg['NT1_input_capsule']=original_config.get('NT1_input_capsule') or {'run_id':original,'manifest_sha256':sha256(original_run/'remote-training-manifest.json')}
 cfg['local_archive_sources']=archive_sources(root,source_id,frozen_start=not entry.get('latest_scientific_source'))
 path=root/f'research/autonomy/activations/NT1-TR17B-tactical-20261109/configs/nt1-{arm.lower()}-science-{sequence:03d}.json'
 return register(root,cfg,path,'Fixed scientific volume from exact latest same-arm complete state, no independent seed restart')
