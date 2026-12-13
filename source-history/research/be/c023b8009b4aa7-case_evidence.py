"""Frozen validation and immutable timer payload; no display/launch code."""
import math,time
from round_scope import ROOT,read,sha,save
from performance_legacy import validate_complete,read_job_report
from control_lifecycle import required_clock
def validate_gpu(folder,variant,protocol):
 raw=read_job_report(folder);s=validate_complete(raw,'B',variant);fee=read(folder/'receipt.json');trace=raw['shared_GPU_load']
 if raw['terminal']['ExecMainStatus']!='0' or raw['terminal']['ControlGroup'] or raw['watchdog']['child_returncode']!=0 or not fee['terminal_proven'] or fee['charged_seconds']>10200:raise ValueError('Actual normal GPU terminal required')
 if not trace['complete'] or trace['coverage']<.99 or trace['maximum_gap_seconds']>5 or trace['violations'] or trace['external_identity']:raise ValueError('Full original GPU monitoring gate failed')
 if s['environment']!=protocol['environment'] or s['successful_first_epoch_unique']!=8335 or s['engineering_version_only']!=111:raise ValueError('Frozen environment and full workload differ')
 if (s['positive_optimizer_steps'],s['actual_batch_sizes'])!=(protocol['expected_positive_optimizer_steps'],protocol['expected_actual_batch_sizes']):raise ValueError('Exact frozen original PPO batch schedule required')
 ar=read(folder/'archive-receipt.json');fixed=protocol['initial_archive_cache_by_arm']['B']
 if ar['initial_cache_policy']!=fixed['policy'] or ar['initial_cache_hashes']!=fixed['hashes']:raise ValueError('Identical original-input-only initial cache missing')
 return raw,s
def fee_terminal(folder):return read(folder/'receipt.json')['terminal_proven']

def complete_required(index,case,folder,protocol,start_ns):
 variant=protocol['order'][index]['variant'];raw,s=validate_gpu(folder,variant,protocol);case_dir=ROOT/'reports'/('case-'+str(index));catalog=read(case_dir/'COMPLETE_ORIGINAL_CATALOG.json');cost=read(case_dir/'CPU_ARCHIVE_COST.json')
 if not catalog['census_exact'] or not catalog['all_original_server_bytes_freshly_hashed'] or not catalog['all_exact_local_original_bytes_verified'] or cost['status']!='PASS' or not cost['terminal_proven']:raise ValueError('Full mandatory original retention incomplete')
 end_ns,seconds=required_clock(start_ns,dict(originals_verified=True,archive_durable=True,application_terminal=True,session_closed=cost['terminal_proven'],terminal_proven=fee_terminal(folder),cleanup_complete=True,native_exit=int(raw['terminal']['ExecMainStatus'])))
 marker={'status':'REQUIRED_COMPLETION_DURABLE','case':case,'index':index,'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'start_monotonic_ns':start_ns,'end_monotonic_ns':end_ns,'primary_end_to_end_seconds':seconds,'GPU_job_seconds':read(folder/'receipt.json')['charged_seconds'],'required_CPU_archive_seconds':cost['charged_seconds'],'all_mandatory_originals_ACKs_and_normal_native_terminal':True,'timer_boundary':'Before GPU wrapper admission through all required CPU source-census/hash/byte retention and final census. Independent report audit only starts after this end.','original_catalog_sha256':sha(case_dir/'COMPLETE_ORIGINAL_CATALOG.json'),'original_proofs_sha256':sha(case_dir/'VERIFIED_ORIGINALS.json'),'GPU_original_report_sha256':sha(folder/'stdout.json'),'CPU_cost_sha256':sha(case_dir/'CPU_ARCHIVE_COST.json')}
 save(case_dir/'CASE_REQUIRED_COMPLETE.json',marker);return marker
def witness(index):
 p=read(ROOT/'PERFORMANCE_PROTOCOL.json');case_dir=ROOT/'reports'/('case-'+str(index));m=read(case_dir/'CASE_REQUIRED_COMPLETE.json');reg=read(ROOT/'reports'/('benchmark-registration-'+str(index).zfill(2)+'.json'));folder=ROOT/'reports'/('job-'+reg['run_case'])
 if m['protocol_sha256']!=sha(ROOT/'PERFORMANCE_PROTOCOL.json') or m['case']!=reg['run_case']:raise ValueError('Original timer identity differs')
 for name,field in [('COMPLETE_ORIGINAL_CATALOG.json','original_catalog_sha256'),('VERIFIED_ORIGINALS.json','original_proofs_sha256'),('CPU_ARCHIVE_COST.json','CPU_cost_sha256')]:
  if sha(case_dir/name)!=m[field]:raise ValueError('Immutable original completion proof changed')
 if sha(folder/'stdout.json')!=m['GPU_original_report_sha256']:raise ValueError('Original GPU bytes changed')
 raw,s=validate_gpu(folder,reg['variant'],p)
 from original_semantics import check
 semantics=check(read(case_dir/'COMPLETE_ORIGINAL_CATALOG.json'),read(case_dir/'VERIFIED_ORIGINALS.json'),m['case'],p['required_artifacts'])
 from shared_trace_check import verify_one
 trace=verify_one(raw['shared_GPU_load'],read(case_dir/'VERIFIED_ORIGINALS.json'))
 if not trace['complete'] or trace['coverage']<.99 or trace['violations'] or trace['maximum_gap_seconds']>5:raise ValueError('Independent raw sensor frame validation failed')
 return {'status':'PASS','case':m['case'],'index':index,'protocol_sha256':m['protocol_sha256'],'primary_end_to_end_seconds':m['primary_end_to_end_seconds'],'required_completion_sha256':sha(case_dir/'CASE_REQUIRED_COMPLETE.json'),'actual_required_artifact_semantics':semantics,'raw_sensor_trace_sha256':trace['raw_sensor_trace_sha256'],'row':{'arm':'B','variant':reg['variant'],'logical_index':4+index,'run_case':m['case'],'source_folder':str(folder),'end_to_end_seconds':m['primary_end_to_end_seconds'],'RSS_bytes':max(raw['watchdog']['peak_owned_process_RSS_bytes']+raw['local_controller_process_RSS_upper_bound_bytes'],1024*2**20),'cold_seconds':sum(x['wall_seconds'] for x in s['two_fresh_process_cold_points']),'retained_bytes':s['retained_logical_bytes'],'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json')}}
