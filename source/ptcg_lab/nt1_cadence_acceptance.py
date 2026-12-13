"""Charged CPU-only regression and exact production source-envelope check."""
import base64,hashlib,json,subprocess,sys,time
from pathlib import Path
from .io import atomic_json,read_json,utcnow,sha256

def run(config,output):
 root=Path(config['project_path']);output=Path(output);began=time.monotonic()
 modules=['test_nt1_tactics','test_nt1_transaction','test_nt1_clock_route','test_nt1_damage_audit','test_nt1_evaluation_contract',
  'test_active_clock','test_systemd_job','test_archive_outbox','test_storage_cadence','test_training_control']
 if config.get('NT1_checkpoint_repair'):
  modules=['test_nt1_checkpoint_reserve','test_nt1_case_receipt','test_nt1_durable_queue_keepalive',
   'test_nt1_outbox','test_storage_cadence','test_training_control','test_nt1_pipeline_accounting']
 if config.get('NT1_clock_health_repair'):
  modules=['test_active_clock','test_clock_health','test_nt1_live_clock','test_nt1_interruption',
   'test_nt1_checkpoint_reserve','test_training_control','test_nt1_case_receipt']
 if config.get('NT1_public_rule_CPU_difference'):
  modules=['test_nt1_tactics','test_nt1_damage_audit','test_nt1_evaluation_contract']
 with (output/'CPU-regression.log').open('wb') as stream:
  result=subprocess.run([sys.executable,'-X','utf8','-m','unittest',*[f'tests.{name}' for name in modules],'-v'],
   cwd=root,stdout=stream,stderr=subprocess.STDOUT,timeout=1200)
 if result.returncode:raise RuntimeError('NT1 CPU regression failed; see CPU-regression.log')
 rule_difference=None
 if config.get('NT1_public_rule_CPU_difference'):
  proof=config['NT1_public_rule_CPU_difference'];test=root/proof['test_script']['path']
  if sha256(test)!=proof['test_script']['sha256'] or sha256(root/'ptcg_lab/nt1_tactics.py')!=proof['candidate_sha256']:
   raise ValueError('Registered rule delta test/source changed')
  with (output/'public-rule-difference.log').open('wb') as stream:
   check=subprocess.run([sys.executable,'-B','-X','utf8',str(test),'-v'],cwd=root,stdout=stream,stderr=subprocess.STDOUT,timeout=300)
  if check.returncode:raise ValueError('Actual public lingering-effect difference regression failed')
  rule_difference={'complete':True,'candidate_sha256':proof['candidate_sha256'],'test_script':proof['test_script'],
   'log_sha256':sha256(output/'public-rule-difference.log'),'D0_zero_and_unaffected_original_inputs_bit_exact':True,
   'unsupported_prize_damage_and_cost_masks_verified':True,'new_scientific_decisions':0}
 linux=None
 if config.get('NT1_clock_health_repair'):
  from .nt1_live_clock_acceptance import run_linux_difference
  linux=run_linux_difference(root,config,output)
 from .nt1_server import trial_source_files
 from .nt1_server_agent import pack_initialization,unpack_initialization
 from .nt1_framework import validate_manifest_local
 gpu=read_json(root/config['native_candidate_config']);bound=validate_manifest_local(root,gpu)
 files=trial_source_files(root,root,gpu)
 for name,data in files.items():compile(data,name,'exec')
 # Actually import the delivered closure in a clean child. Syntax and a
 # source hash cannot establish that pruned runtime dependencies are present.
 isolated=output/'isolated-delivery';isolated.mkdir()
 for name,data in files.items():
  path=isolated/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
 smoke_job=isolated/'nt1-import-smoke';smoke_job.mkdir()
 code="import sys,os;sys.path.insert(0,"+repr(str(isolated.resolve()))+");os.environ['PTCG_JOB_RUN_ID']='nt1-import-smoke';os.environ['PTCG_JOB_LEASE_EPOCH']='1';import ptcg_lab.nt1_server_worker,ptcg_lab.nt1_train,ptcg_lab.nt1_prepare,ptcg_lab.nt1_cold_recovery,ptcg_lab.nt1_gpu_checks;from ptcg_lab.nt1_framework import observe;observe('worker',"+repr(str(smoke_job.resolve()))+").finish();print('delivered entrypoints and actual role observer PASS')"
 with (output/'delivered-import-smoke.log').open('wb') as stream:
  imported=subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',code],cwd=isolated,stdout=stream,stderr=subprocess.STDOUT,timeout=120)
 if imported.returncode:raise RuntimeError('Actual isolated delivered imports failed; see delivered-import-smoke.log')
 payload={name:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for name,data in files.items()}
 packet={'files':payload,'manifest_base64':base64.b64encode((root/gpu['framework_v3_manifest']['path']).read_bytes()).decode()}
 packed=pack_initialization(packet);wire=json.dumps(packed,separators=(',',':')).encode()
 if len(wire)>=1024**2 or unpack_initialization(packed)!=packet:raise ValueError('Actual source packet exceeds frame or changes bytes')
 if bound['runtime_sources']!={name:row['sha256'] for name,row in payload.items()}:raise ValueError('Runtime source map incomplete')
 row={'at':utcnow(),'complete':True,'engineering_only':True,'CPU_only':True,'scientific_decision_credit':0,
  'new_native_samples':0,'optimizer_steps_executed':0,'regression_modules':modules,
  'runtime_manifest':gpu['framework_v3_manifest'],'all_actual_sources_compiled':True,
  'source_count':len(files),'source_bytes':sum(map(len,files.values())),
  'source_encoded_original_bytes':packed['files_zlib']['raw_bytes'],'compressed_control_bytes':len(wire),
  'outer_control_frame_limit_bytes':1024**2,'source_decode_limit_bytes':2*1024**2,
  'exact_source_codec_roundtrip':True,'actual_isolated_delivery_import_and_role_observer_passed':True,
  'isolated_import_log_sha256':sha256(output/'delivered-import-smoke.log'),'regression_log_sha256':sha256(output/'CPU-regression.log'),
  'GPU_and_native_difference_acceptance_still_pending':not bool(config.get('NT1_checkpoint_repair') or config.get('NT1_clock_health_repair')),
  'unchanged_GPU_math_native_adapter_evidence_reused':bool(config.get('NT1_checkpoint_repair') or config.get('NT1_clock_health_repair')),
  'latest_exact_GPU_restore_required_before_any_science':bool(config.get('NT1_checkpoint_repair') or config.get('NT1_clock_health_repair')),
  'actual_Linux_live_clock_difference':linux,
  'seconds':time.monotonic()-began}
 row['public_rule_CPU_difference']=rule_difference
 atomic_json(output/'NT1-CPU-RUNTIME-ACCEPTED.json',row);atomic_json(output/'metrics.json',row)
