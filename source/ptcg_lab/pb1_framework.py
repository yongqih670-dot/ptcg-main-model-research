"""PB1 source-bound engineering/science roles on the immutable v2 codec."""
import base64,hashlib,json,os,re
from pathlib import Path
from .io import read_json,sha256
from .pb1_scope import AUTH,validate_remote
from .framework_v3_runtime import flags

SWITCHES={'control_cache':True,'journal_cache':True,'outbox_cache':True,'capacity_transaction':False,'progress_coalescing':True,'exit_evidence':True}
REQUIRED=('original_full_B_model_and_explicit_new_optimizer_rule_verified',
 'full_source_hash_ID_and_trajectory_binding_verified',
 'offline_test_IDs_and_teacher_date_split_frozen_before_science',
 'actor_only_supervision_and_complete_game_full_BPTT_verified',
 'full_distribution_and_value_CPU_GPU_parity_verified',
 'real_optimizer_and_cold_next_step_within_repeatability_verified',
 'all_RNG_exact_and_two_points_cold_restored', 'full_hash_archive_ACK_verified',
 'concrete_opponent_policy_plus_deck_native_verified', 'fixed_multi_deck_sampling_weights_verified',
 'reliable_cadence_and_outbox_keepalive_verified',
 'capacity_and_process_identity_verified','inference_adapter_privacy_reset_verified')
SUPERVISED_REQUIRED=('original_full_B_model_and_explicit_new_optimizer_rule_verified',
 'full_source_hash_ID_and_trajectory_binding_verified',
 'offline_test_IDs_and_teacher_date_split_frozen_before_science',
 'actor_only_supervision_and_complete_game_full_BPTT_verified',
 'full_distribution_and_value_CPU_GPU_parity_verified',
 'real_optimizer_and_cold_next_step_within_repeatability_verified',
 'all_RNG_exact_and_two_points_cold_restored','full_hash_archive_ACK_verified',
 'reliable_cadence_and_outbox_keepalive_verified','capacity_and_process_identity_verified')

def validate_report(row,learning_role=None):
 required=SUPERVISED_REQUIRED if learning_role in ('BC','OPPONENT_BC') else REQUIRED
 if (row.get('complete') is not True or row.get('scientific_decision_credit')!=0
     or any(row.get(k) is not True for k in required)
     or (learning_role is not None and learning_role not in row.get('accepted_learning_roles',[]))):
  raise ValueError('PB1 real inherited-model/data/multi-deck difference acceptance is incomplete')
 return row

def validate_manifest_local(root,config):
 root=Path(root);ref=config['framework_v3_manifest']
 if sha256(root/ref['path'])!=ref['sha256']:raise ValueError('PB1 runtime manifest changed')
 bound=read_json(root/ref['path'])
 if bound['authority']!=AUTH or bound['optimizations']!=SWITCHES:raise ValueError('PB1 runtime scope changed')
 for name,digest in bound['runtime_sources'].items():
  if sha256(root/name)!=digest:raise ValueError('PB1 runtime source changed: '+name)
 return bound

def manifest_fields(root,config):
 validate_manifest_local(root,config);ref=config['framework_v3_manifest']
 result={'framework_v3_manifest_sha256':ref['sha256'],
  'framework_v3_manifest_base64':base64.b64encode((Path(root)/ref['path']).read_bytes()).decode(),
  'framework_v3_optimizations':SWITCHES,'PB1_native_acceptance':config['engineering_only']}
 if not config['engineering_only']:
  proof=config['PB1_acceptance_bundle'];raw=(Path(root)/proof['path']).read_bytes()
  if hashlib.sha256(raw).hexdigest()!=proof['sha256']:raise ValueError('PB1 acceptance bundle changed')
  validate_report(json.loads(raw),config['PB1_learning_role'])
  result['PB1_acceptance_bundle']={'sha256':proof['sha256'],'base64':base64.b64encode(raw).decode()}
 return result

def admit_ticket(root,job,ticket,manifest):
 from .server_workspace import inside
 raw=base64.b64decode(manifest['framework_v3_manifest_base64'],validate=True)
 if len(raw)>160*2**10 or hashlib.sha256(raw).hexdigest()!=manifest['framework_v3_manifest_sha256']:
  raise ValueError('PB1 runtime manifest transport changed')
 bound=json.loads(raw)
 if bound['authority']!=AUTH or bound['optimizations']!=SWITCHES or manifest['framework_v3_optimizations']!=SWITCHES:
  raise ValueError('PB1 delivered switches differ')
 for name,digest in bound['runtime_sources'].items():
  if sha256(inside(root,job/'control'/name))!=digest:raise ValueError('PB1 source package differs: '+name)
 with (job/'framework-v3-native-manifest.json').open('xb') as stream:
  stream.write(raw);stream.flush();os.fsync(stream.fileno())
 engineering=manifest.get('engineering_only')
 if type(engineering) is not bool or manifest.get('PB1_native_acceptance')!=engineering:raise ValueError('PB1 role differs')
 ticket.update(framework_v3_approved=True,framework_v3_manifest_sha256=manifest['framework_v3_manifest_sha256'],
  PB1_framework_role='engineering' if engineering else 'scientific')
 if not engineering:
  proof=manifest['PB1_acceptance_bundle'];data=base64.b64decode(proof['base64'],validate=True)
  if len(data)>256*2**10 or hashlib.sha256(data).hexdigest()!=proof['sha256']:raise ValueError('PB1 actual acceptance differs')
  report=validate_report(json.loads(data),manifest['PB1_arm'])
  if report['framework_v3_manifest_sha256']!=manifest['framework_v3_manifest_sha256']:raise ValueError('PB1 acceptance runtime differs')
  ticket['PB1_acceptance_bundle_sha256']=proof['sha256']

def payload_fields(manifest):
 result={k:manifest[k] for k in ('framework_v3_manifest_sha256','framework_v3_optimizations','PB1_native_acceptance')}
 if not manifest['engineering_only']:result['PB1_acceptance_bundle_sha256']=manifest['PB1_acceptance_bundle']['sha256']
 return result

def admitted_switches(config,output):
 output=Path(output).resolve();ticket=read_json(output/'ticket.json')
 if (ticket['run_id'],str(ticket['lease_epoch']))!=(os.environ.get('PTCG_JOB_RUN_ID'),os.environ.get('PTCG_JOB_LEASE_EPOCH')):
  raise ValueError('PB1 process identity differs')
 validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
 role='engineering' if config.get('PB1_native_acceptance') else 'scientific'
 if ticket.get('PB1_framework_role')!=role or ticket.get('framework_v3_approved') is not True:raise ValueError('PB1 role not admitted')
 digest=config['framework_v3_manifest_sha256'];path=output/'framework-v3-native-manifest.json'
 if ticket['framework_v3_manifest_sha256']!=digest or sha256(path)!=digest:raise ValueError('PB1 runtime binding differs')
 bound=read_json(path);package=Path(__file__).resolve().parents[1]
 if bound['authority']!=AUTH or bound['optimizations']!=SWITCHES or flags(config['framework_v3_optimizations'])!=SWITCHES:
  raise ValueError('PB1 runtime switches differ')
 for name,wanted in bound['runtime_sources'].items():
  file=(package/name).resolve()
  if not file.is_relative_to(package) or file.is_symlink() or sha256(file)!=wanted:raise ValueError('PB1 runtime source changed')
 if role=='scientific' and ticket.get('PB1_acceptance_bundle_sha256')!=config.get('PB1_acceptance_bundle_sha256'):
  raise ValueError('PB1 actual acceptance binding missing')
 os.environ['PTCG_TR15_V3_ACTIVE']='1';os.environ['PTCG_TR15_JOB_DIRECTORY']=str(output)
 return dict(SWITCHES)

def observe(role,output,epoch=None):
    from .framework_v3_runtime import ExitEvidence
    from .framework_v3_exit import RoleObserver
    output=Path(output).resolve();epoch=int(epoch or os.environ['PTCG_JOB_LEASE_EPOCH'])
    if output.name!=os.environ.get('PTCG_JOB_RUN_ID'):raise ValueError('Exit observer job identity differs')
    process={'pid':os.getpid()}
    if os.name=='posix':
        process.update(start_ticks=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19],
                       host_boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())
    else:
        # The GPU controller environment deliberately has fewer packages.
        # Bind native Windows creation time without installing dependencies.
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GetCurrentProcess.restype=wintypes.HANDLE
        kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]
        created,ended,kernel_time,user_time=(wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(kernel.GetCurrentProcess(),*[ctypes.byref(t) for t in (created,ended,kernel_time,user_time)]):
            raise ctypes.WinError(ctypes.get_last_error())
        process['creation_FILETIME_100ns']=(created.dwHighDateTime<<32)|created.dwLowDateTime
    return RoleObserver(ExitEvidence(output,output.name,epoch,output.name+'-'+str(epoch),role,process_identity=process))

def storage_ceiling(ticket):
 from .storage_profile import ticket_ceiling
 from .pb1_scope import SERVER_PHASE_HARD_BYTES
 validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
 if ticket_ceiling(ticket)<SERVER_PHASE_HARD_BYTES or ticket.get('workspace_hard_max_bytes')!=SERVER_PHASE_HARD_BYTES:
  raise ValueError('PB1 signed prospective12GiB phase growth boundary differs')
 return SERVER_PHASE_HARD_BYTES


def capacity_signals(capacity, profile):
 """Display the stricter PB1 phase boundary without rewriting its base marker."""
 if not isinstance(capacity,dict) or 'workspace_bytes' not in capacity:
  return {'capacity_observation_available':False}
 from .storage_profile import validate
 from .pb1_scope import SERVER_PHASE_HARD_BYTES
 validate(profile,profile['root'])
 if capacity.get('hard_max_bytes')!=SERVER_PHASE_HARD_BYTES or profile['hard_max_bytes']<SERVER_PHASE_HARD_BYTES:
  raise ValueError('Observed capacity differs from the signed PB1 phase boundary')
 used,growth,free=capacity['workspace_bytes'],capacity.get('forecast_growth_bytes',0),capacity['free_bytes']
 if any(type(v) is not int or v<0 for v in (used,growth,free)):
  raise ValueError('PB1 capacity observation has invalid byte counters')
 warning=min(profile['warning_bytes'],SERVER_PHASE_HARD_BYTES-2*2**30)
 reserve=profile['free_reserve_bytes']
 return {'capacity_observation_available':True,'workspace_warning':used+growth>=warning,
  'free_space_warning':free-growth<reserve+5*2**30,'hard_max_bytes':SERVER_PHASE_HARD_BYTES,
  'warning_bytes':warning,'free_reserve_bytes':reserve,'persistent_profile_hard_max_bytes':profile['hard_max_bytes'],
  'stricter_phase_limit_preserved':True}
