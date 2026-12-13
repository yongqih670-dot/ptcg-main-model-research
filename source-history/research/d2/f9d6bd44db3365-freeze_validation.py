import ast,hashlib,json,pathlib
R=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def main():
    for p in R.glob('*.py'):ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
    frozen=read(R/'reports/FROZEN_SOURCES.json')
    for n,h in frozen.items():assert sha(R/n)==h
    save(R/'reports/REAL_VALIDATION_PLAN.json',{'status':'FROZEN_BEFORE_GPU_ATTEMPT','case':read(R/'reports/CASE.json')['case'],
        'source_manifest_sha256':read(R/'reports/deploy-result.json')['manifest_sha256'],'source_files':frozen,
        'one_GPU_attempt':True,'whole_GPU_seconds_max':1200,'service_runtime_max_seconds':1120,'monitor_session_seconds_max':1100,
        'actual_diagnostic_load_target_seconds':900,'load':'Owned FP32 4096x4096 matrix multiplies, sample repeat check, owned4MiB file reads at<=4MiB/s, bounded progress save; zero PPO/model/science.',
        'limits':{'CPU_cores':1,'RAM_GiB':8,'own_GPU_GiB':10,'foreign_processes':0,'physical_GPU_free_GiB':20,'GPU_index':4,'GPU_uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e'},
        'query_subcommand_seconds_max':2,'previous_measurement_start_to_complete_information_seconds_max':5,'fresh_resampling_max':1,
        'coverage_min':.99,'required_final_fresh_measurement_after_worker_exit':True,
        'independent_audit':'All full XML/query diagnostics, child reaping, monotonic starts/ends, interval union and99pct coverage; also require stricter previous-measurement uncertainty lower bound>=99pct; fresh local hashes and unchanged final server census.',
        'real_failure_stops_without_second_diagnostic':True,'final_activation':False,'B4_started':False,
        'existing_V13_full8335_PPO_two_cold_and_V15_archive_evidence_reused':True,
        'no_inference_of_B15pct_speed_gate_from_monitor_only_test':True})
    save(R/'reports/CPU-component-review.json',{'kind':'CPU','seconds':120,'method':'Conservative additional allowance for component code/control/clock/coverage review, syntax checks, fixed plan and ongoing small read-only local inspections; separate actual CPU/GPU jobs charged once','science_credit':0})
    print(json.dumps({'plan_sha256':sha(R/'reports/REAL_VALIDATION_PLAN.json'),'frozen_source_files':len(frozen)}))
if __name__=='__main__':main()
