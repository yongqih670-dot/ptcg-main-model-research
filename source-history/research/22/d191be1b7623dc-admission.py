"""Pure CPU pre-admission; never authorizes GPU, capacity changes or another round."""
import math
def admit(max_query_plus_inventory_record_bytes,load_seconds,preflight_samples=300,growth_reserve_bytes=96*2**20):
    if not 0<load_seconds<=1200 or max_query_plus_inventory_record_bytes<=0:raise ValueError('Finite measured volume inputs required')
    # Include startup/exit slots, then +30%; no assumed compression in decoded cap.
    gpu_decoded=math.ceil((math.ceil(load_seconds)+22)*max_query_plus_inventory_record_bytes*2*1.3)
    cpu_decoded=math.ceil((preflight_samples+2)*max_query_plus_inventory_record_bytes*2*1.3)
    if max(gpu_decoded,cpu_decoded)>256*2**20:raise ValueError('Decoded stream quota cannot hold measured+30pct forecast; do not start GPU')
    physical=2*32*2**20;other=32*2**20
    if physical+other>growth_reserve_bytes:raise ValueError('Physical whole-case retained capacity insufficient before start')
    return {'CPU_decoded_forecast_with30pct_bytes':cpu_decoded,'GPU_decoded_forecast_with30pct_bytes':gpu_decoded,
            'each_trace_decoded_quota_bytes':256*2**20,'each_trace_physical_quota_bytes':32*2**20,
            'whole_case_physical_growth_reserve_bytes':physical+other,'requires_existing_project_capacity_and_free20GiB_check':True,
            'RAM_diagnostic_upper_bound_bytes':(2+16+2)*2**20,'new_GPU_authority':False}
