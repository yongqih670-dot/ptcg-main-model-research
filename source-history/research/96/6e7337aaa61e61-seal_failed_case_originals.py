"""Original-case CPU sealing only; no valid timing/sample or retry is made."""
import json,pathlib,sys,time
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R.parents[4]))
import b4_archive as archive
from round_scope import read,sha,save,protocol_check
from performance_legacy import read_job_report
from accounting import available

def failed_index(folder,protocol):
 # A genuine zero-record transport ledger is preserved as absent. Do not
 # create a placeholder ACK log or claim an incomplete update is complete.
 if (folder/'actual-archive-ACKs.jsonl').exists():return original_index(folder,protocol)
 receipt=read(folder/'archive-receipt.json')
 if receipt['complete_full_hash_ACKs']!=0 or receipt['raw_original_bytes_ACKed']!=0:raise ValueError('Missing nonzero original ACK ledger')
 from archive_index import existing_sources
 source=existing_sources();allowed={r['sha256'] for r in protocol['source_files'].values()};proofs={}
 for arm in ['A','B']:
  for p in read(R/'INPUT_SOURCES.json')[arm]['index']['points']:
   for ref in [p['model']['object'],p['tail'],*p['references'],*([p['manifest']] if 'manifest' in p else [])]:allowed.add(ref['sha256'])
 for h,p in source.items():
  if h not in allowed:continue
  if isinstance(p,dict):proofs[h]={'kind':'original_full_hash_ACK','source':str(p['archive_root']),'ACK':p['ack'],'bytes':p['ack']['bytes']}
  else:proofs[h]={'kind':'exact_retained_original_file','source':str(p),'bytes':p.stat().st_size}
 for name,row in protocol['source_files'].items():proofs[row['sha256']]={'kind':'exact_retained_original_file','source':str(R/name),'bytes':row['bytes']}
 proofs[sha(R/'PERFORMANCE_PROTOCOL.json')]={'kind':'exact_retained_original_file','source':str(R/'PERFORMANCE_PROTOCOL.json'),'bytes':(R/'PERFORMANCE_PROTOCOL.json').stat().st_size}
 return proofs,{'policy':'STATIC_FROZEN_PACKET_ORIGINAL_INPUTS_AND_GENUINE_ZERO_CURRENT_ACKS','original_ACK_log_absence_preserved':True,'original_ACK_count':0,'previous_measured_output_cache':False}

if __name__=='__main__':
 protocol_check()
 if not (R/'reports/STOP_LOSS.json').exists() or len(list((R/'reports').glob('benchmark-registration-*.json')))!=1:raise ValueError('Only stopped original first case sealing')
 if available()['CPU']<1920:raise ValueError('Original bounded archival and final seal cannot fit')
 directory=R/'reports/case-0';reg=read(R/'reports/benchmark-registration-00.json');folder=R/'reports'/('job-'+reg['run_case']);raw=read_job_report(folder)
 if raw['returncode']==0 or raw['terminal']['MainPID']!='0' or raw['terminal']['ControlGroup']:raise ValueError('Failed original must be exact terminal before sealing')
 if (directory/'CASE_REQUIRED_COMPLETE.json').exists() or (directory/'CASE_ACCEPTED.json').exists():raise ValueError('Never reclassify a finished measurement')
 save(directory/'FAILURE_SEAL_ONLY.json',{'status':'FORENSIC_CPU_RETENTION_NOT_A_NEW_ATTEMPT_OR_PERFORMANCE_COMPLETION','original_failed_GPU_case':reg['run_case'],'original_GPU_receipt_sha256':sha(folder/'receipt.json'),'original_GPU_report_sha256':sha(folder/'stdout.json'),'original_native_exit':raw['terminal']['ExecMainStatus'],'zero_GPU_retry':True,'no_primary_timer_reset_or_completion':True,'all_new_costs_inside_original86min_CPU':True})
 if not (R/'reports/preparation-final-audit.json').exists():save(R/'reports/preparation-final-audit.json',{'aggregation_id':'framework-v16-final-audit','kind':'CPU','charged_seconds':120,'method':'Prepaid bounded failed-case original/monitor/fee/closure audit; no duplicate local audit fee','science_credit':0})
 original_index=archive.known_current_originals;archive.known_current_originals=failed_index
 try:result=archive.CaseArchive(0,folder,raw).run()
 finally:archive.known_current_originals=original_index
 save(directory/'FAILED_CASE_ORIGINALS_SEALED.json',{'status':'PASS_ORIGINALS_ONLY_GPU_CASE_STILL_INVALID','original_case':reg['run_case'],'files':len(result['files']),'original_bytes':sum(r['bytes'] for r in result['files']),'catalog_sha256':sha(directory/'COMPLETE_ORIGINAL_CATALOG.json'),'proofs_sha256':sha(directory/'VERIFIED_ORIGINALS.json'),'no_GPU_retry':True,'no_new_performance_sample':True,'science_credit':0});print(json.dumps({'status':'FAILED_CASE_ORIGINALS_SEALED_WITHOUT_RERUN','files':len(result['files']),'bytes':sum(r['bytes'] for r in result['files'])}))
