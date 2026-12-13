from common import *
import psutil
import math
def main():
    guard(180+1050)
    assert read(R/'reports/old-archive/INDEPENDENT_AUDIT.json')['all_local_original_hashes_and_exact_final_census']
    cpu=read(R/'reports/CPU_SERVICE_RESULT.json');assert cpu['returncode']==0 and cpu['independently_empty_original_cgroup']
    assert cpu['preflight']['status']=='PASS' and cpu['preflight']['volume_admission']['status']=='PASS'
    assert cpu['preflight']['stricter_metrics']['coverage']>=.99
    v=cpu['preflight']['volume_admission']
    # Full-run99% allows at most4 interior2s timeouts; first/final brackets add
    # at most2. Keep decoded2attempts/slot quota, but physical archival forecast
    # uses actual normal stream plus ALL6 tolerable timeout records and margins.
    pair=v['measured_query_plus_inventory_bytes_with_GPU_birth_allowance']
    normal_decoded=math.ceil(((900+22)*pair+6*pair)*1.3)
    physical=math.ceil(normal_decoded*min(1.05,v['observed_gzip_ratio']*1.3))
    wire=math.ceil(physical*1.02*4/3)+math.ceil(physical/(2**20))*1024+2048
    archive_seconds=math.ceil(((2*physical+64*2**10)/(4*2**20)+wire/(128*2**10))*1.3+30)
    assert physical<=32*2**20 and archive_seconds<=180,'Projected physical trace cannot fit fixed bounded archival; no GPU'
    assert not (R/'reports/GPU-ATTEMPT.json').exists()
    assert psutil.virtual_memory().available>=8*2**30 and psutil.disk_usage(str(P)).free>=20*2**30
    value=readonly_rpc((R/'remote_control.py').read_text(encoding='utf-8'),{'stage':'probe'},'pre-GPU-fresh-resource',180)
    assert value['total_logical_bytes']+96*2**20<240*2**30 and value['physical_free_bytes']-96*2**20>=20*2**30 and value['host_memory']['MemAvailable']>=10*2**30
    save(R/'reports/FRESH_PRE_GPU_GUARD.json',value)
    save(R/'VALIDATION_PROTOCOL.json',{'status':'FROZEN_BEFORE_ONLY_GPU_ATTEMPT','source_manifest_sha256':read(R/'reports/NEW_SOURCE.json')['manifest_sha256'],
      'scope_sha256':sha(R/'SCOPE.json'),'old_full_originals_independent_audit_sha256':sha(R/'reports/old-archive/INDEPENDENT_AUDIT.json'),
      'CPU_real_service_sha256':sha(R/'reports/CPU_SERVICE_RESULT.json'),'fresh_resource_sha256':sha(R/'reports/FRESH_PRE_GPU_GUARD.json'),
      'GPU_whole_seconds_max':1200,'GPU_service_seconds_max':1120,'monitor_seconds_max':1100,'diagnostic_load_seconds':900,
      'CPU_total_seconds_max':3000,'CPU_used_before_GPU':paid()['CPU'],'CPU_mandatory_post_archive_and_seal_reserve_seconds':1050,
      'attempts':1,'no_automatic_retry_or_B4_or_scientific_training':True,'fixed_GPU_index':4,'fixed_GPU_uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e',
      'single_query_timeout_seconds':2,'complete_information_original_window_seconds':5,'fresh_resampling_max':1,'minimum_actual_coverage':.99,
      'stricter_previous_good_measurement_uncertainty_must_also_pass':True,'decoded_trace_bytes_max':256*2**20,'physical_trace_bytes_max':32*2**20,'diagnostic_recent_RAM_bytes_max':2*2**20,
      'forecast':cpu['preflight']['volume_admission'],'archival_physical_forecast':{'normal_and6tolerable_timeouts_plus30pct_decoded_bytes':normal_decoded,'physical_bytes_with_compression_margin':physical,'wire_bytes_with_expansion_bound':wire,'archive_job_seconds_with30pct':archive_seconds},
      'mandatory_post_archive_source_sha256':sha(R/'post_archive.py'),'archive_server_source_sha256':sha(R/'archive_server.py'),
      'end_to_end_required':'Actual monitored GPU calculation/save/normal exit, complete original gzip-chunk archival, unchanged final census, independent raw replay, full fee seal; component acceptance only. V13 PPO/cold/math and V15 archival evidence reused; no performance claim.'})
    print(json.dumps({'status':'READY_FOR_ONLY_GPU_ATTEMPT','CPU_used':paid()['CPU'],'post_CPU_reserved':1050,'protocol_sha256':sha(R/'VALIDATION_PROTOCOL.json')}))
if __name__=='__main__':main()
