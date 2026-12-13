"""Fail closed once; no automatic replacement, retry, or later GPU round."""
import hashlib,json
from pathlib import Path
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def require_control_chain(root):
 root=Path(root);proof=read(root/'reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json')
 if proof['status']!='PASS' or not all(proof['gates'].values()):raise ValueError('Entire control chain must pass before any GPU work')
 for n,h in proof['source_hashes'].items():
  if sha(root/n)!=h:raise ValueError('Integrated control-chain source changed: '+n)
 return proof
def require_preaccept(root):
 root=Path(root);require_control_chain(root)
 if (root/'reports/STOP_LOSS.json').exists():raise RuntimeError('Stop-loss latched: GPU execution held for consolidated review')
 reg=read(root/'reports/PREACCEPT_REGISTRATION.json');folder=root/'reports'/('job-'+reg['run_case'])
 raw=read(folder/'stdout.json');fee=read(folder/'receipt.json');s=raw['summary'];trace=raw['shared_GPU_load']
 if raw['returncode']!=0 or raw['terminal']['MainPID']!='0' or raw['terminal']['ControlGroup'] or not fee['terminal_proven'] or fee['kind']!='GPU' or fee['charged_seconds']>3600:raise ValueError('Real finite GPU preaccept exit not proven')
 if s['status']!='PASS' or not s['control_preaccept_only'] or s['is_performance_sample'] or s['completed_PPO_updates']!=0 or s['positive_optimizer_steps']!=2:raise ValueError('Real engineering computation/save preaccept incomplete')
 if len(s['two_fresh_process_cold_points'])!=2 or not all(x['status']=='PASS' and x['full_state_exact'] and x['all_RNG_exact'] and x['next_step_max_error']<=5e-6 for x in s['two_fresh_process_cold_points']):raise ValueError('Real fresh-process cold recoveries incomplete')
 if not s['extra_evidence_full_ACK']['lossless_original_bytes'] or not trace['complete'] or trace['coverage']<.99 or trace['maximum_gap_seconds']>5 or trace['violations']:raise ValueError('Full archive and monitor acceptance incomplete')
 if raw['watchdog']['child_returncode']!=0:raise ValueError('Independent watchdog did not exit normally')
 manifest={x['path']:x['sha256'] for x in read(folder/'manifest.json')}
 for n in ['checkpoint_watchdog.py','control_preaccept_worker.py','archive_session.py','archive_controller.py','shared_gpu_entry.py','process_exit_guard.py','remote_job.py','run_job.py']:
  if manifest.get(n)!=sha(root/n):raise ValueError('GPU-preaccepted control source changed: '+n)
 return {'status':'PASS','case':reg['run_case'],'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json'),'boundary_sha256':sha(root/'USER_EXECUTION_BOUNDARIES.json')}
def admit_GPU(root,preaccept):
 root=Path(root)
 if (root/'reports/STOP_LOSS.json').exists():raise RuntimeError('Stop-loss latched: no automatic further GPU work')
 require_control_chain(root)
 if preaccept:
  if (root/'reports/PREACCEPT_REGISTRATION.json').exists() or list((root/'reports').glob('benchmark-registration-*.json')):raise RuntimeError('Only one preaccept attempt before measurements; no restart')
 else:require_preaccept(root)
def latch_failure(root,case,reason):
 path=Path(root)/'reports/STOP_LOSS.json'
 if path.exists():return
 with path.open('x',encoding='utf-8') as f:json.dump({'status':'STOP_AND_CONSOLIDATED_REVIEW_REQUIRED','case':case,'reason':reason,'automatic_GPU_retry':False,'automatic_new_four_case_round':False,'preserve_all_originals_and_fees':True,'science_credit':0},f,indent=2)
