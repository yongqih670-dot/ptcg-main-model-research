"""Bounded local timing correctness/overhead evidence; no optimizer or GPU."""
import copy,json,random,statistics,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def main():
    started=time.perf_counter();sp=root/'research/autonomy/state.json';state=read_json(sp)
    assert not state.get('active_job') and not (root/'research/autonomy/job.lock').exists()
    import numpy as np
    import torch
    from ptcg_lab import phase_timing
    from ptcg_lab.rl_core import load_full_actor,evaluate_decisions
    from ptcg_lab.volume_interrupted_audit import equal
    torch.set_num_threads(2)
    f=root/'runs/20261028T093904Z_tr12-full-state-tail_e16975/current-endpoint-numeric-reference.pt'
    data=torch.load(f,map_location='cpu',weights_only=False)
    model,features,_=load_full_actor(root/'agents/frozen/ppo-zero-anchor','959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea','cpu',reset_value=False)
    model.load_state_dict(data['model'],strict=True);model.eval()
    def rng():return (random.getstate(),np.random.get_state(),torch.get_rng_state())
    baseline=rng()
    with torch.no_grad():plain=evaluate_decisions(model,data['fixture'],features.b.STOP)
    assert equal(baseline,rng())
    phase_timing._timer=phase_timing.Timer()
    with torch.no_grad(),phase_timing.span('fixture_forward_check'):
        timed=evaluate_decisions(model,data['fixture'],features.b.STOP)
    assert equal(plain,timed) and equal(baseline,rng())
    samples=[];n=50000
    for _ in range(5):
        a=time.perf_counter()
        for i in range(n):
            with phase_timing.span('microcheck'):pass
        samples.append((time.perf_counter()-a)/n)
    phase_timing._timer=None
    modules=['tests.test_bounded_io','tests.test_bounded_read','tests.test_training_control','tests.test_archive_barrier']
    t=time.perf_counter();tests=subprocess.run([sys.executable,'-B','-m','unittest',*modules],cwd=root,capture_output=True,text=True,encoding='utf-8',timeout=120)
    test_seconds=time.perf_counter()-t
    candidate=root/'research/framework_optimization';manifest=read_json(candidate/'reports/delivery_manifest.json')
    for item in manifest['files']:
        p=(candidate/item['path']).resolve()
        assert candidate.resolve() in p.parents and sha256(p)==item['sha256']
    elapsed=time.perf_counter()-started
    report={'at':utcnow(),'complete':tests.returncode==0,'real_current_endpoint_fixture_decisions':48,
        'timing_enabled_outputs_bitwise_equal':True,'Python_NumPy_torch_RNG_unchanged':True,
        'empty_aggregate_span_seconds_samples':samples,'empty_aggregate_span_seconds_median':statistics.median(samples),
        'no_end_to_end_speedup_claim':True,'tests':{'modules':modules,'returncode':tests.returncode,'stderr':tests.stderr,'seconds':test_seconds},
        'candidate_manifest':{'path':'research/framework_optimization/reports/delivery_manifest.json','sha256':sha256(candidate/'reports/delivery_manifest.json')},
        'candidate_files_verified':len(manifest['files']),'candidate_optimizations_applied':False,
        'code':{n:sha256(root/n) for n in ['ptcg_lab/phase_timing.py','ptcg_lab/rl_core.py','ptcg_lab/rl_collector.py','ptcg_lab/bounded_io.py','ptcg_lab/volume_tail.py']},
        'new_scientific_samples':0,'optimizer_steps':0,'CPU_seconds':elapsed}
    dest=root/'research/autonomy/engineering/TR12-low-overhead-timing-acceptance-20261028.json'
    assert not dest.exists();atomic_json(dest,report)
    # Include earlier bounded tests and transport-frame validation exactly once.
    extra=1.9614886+1.7080885+1.6917732
    state['budget_used']['cpu_job_wall_hours']+=(elapsed+extra)/3600
    state.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_LOW_OVERHEAD_TIMING_ACCEPTANCE',
        'budget_hypothesis_id':'TR12','CPU_seconds':elapsed+extra,'extra_observed_test_probe_preflight_seconds':extra,
        'evidence':{'path':dest.relative_to(root).as_posix(),'sha256':sha256(dest)}})
    state['updated_at']=utcnow();atomic_json(sp,state)
    if tests.returncode:raise RuntimeError(tests.stderr)
    print({'report':str(dest),'CPU_seconds':elapsed,'aggregate_span_microseconds':statistics.median(samples)*1e6,'tests':tests.stderr.strip(),'candidate_files_verified':len(manifest['files'])})

if __name__=='__main__':main()
