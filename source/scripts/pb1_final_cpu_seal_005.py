"""Last bounded metadata/CPU audit closure of original engineering raw005."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
RUN='20261110T022303Z_pb1-joint-supervised-005_82dd5b'


def work(folder):
    run=ROOT/'runs'/RUN
    exact=read_json(run/'CPU-terminal-completion-004/EXACT_BYTE_RECONSTRUCTION.json')
    if not exact['complete'] or exact['original_export_sha256']!=exact['actual_recreated_export_sha256']:raise ValueError('Exact original bytes missing')
    actual=read_json(run/'remote-results/trial-metrics.json')
    terminal=read_json(run/'CPU-terminal-completion-002/remote-terminal-CPU.json')
    if not actual['complete'] or not actual['engineering_only'] or terminal['service_properties']['Result']!='success':raise ValueError('Real successful engineering source only')
    if (run/'metrics.json').exists() or (run/'remote-terminal.json').exists():raise ValueError('Append actual missing records only, never replace failure evidence')
    atomic_json(run/'remote-terminal.json',terminal)
    actual.update(final_service_identity=terminal['identity'],controlled_outcome='GPU_success_with_same_original_raw_CPU_terminal_archive',
        original_local_wrapper_exit15_retained=True,original_wrapper_attempt_reclassified=False,
        endpoint_original_bytes_exact_reconstructed_from_complete_checkpoint_and_original_ZIP_tail=True,
        remote_manifest_sha256=sha256(run/'remote-training-manifest.json'),promotion_eligible=False)
    atomic_json(run/'metrics.json',actual)
    from ptcg_lab.pb1_archive_audit import run as audit
    output=run/'postflight'/RUN;output.mkdir(parents=True,exist_ok=True)
    audit({'project_path':str(ROOT),'source_run_id':RUN},output)
    atomic_json(folder/'ACTUAL_ENGINEERING_COMPLETED.json',{'at':utcnow(),'complete':True,'actual_GPU_service_successful':True,
        'actual_terminal':{'path':(run/'remote-terminal.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'remote-terminal.json')},
        'all_queued_original_bytes_ACK_verified':True,'endpoint_exact_full_reliable_model_verified':True,
        'CPU_archive_proof':{'path':(output/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(output/'metrics.json')},
        'original_wrapper_exit15_and_all_CPU_failures_fees_retained':True,'new_GPU_optimizer_attempt_or_raw':False})


def main():
    p=argparse.ArgumentParser();p.add_argument('--child',action='store_true');a=p.parse_args()
    run=ROOT/'runs'/RUN;folder=run/'CPU-terminal-completion-005'
    if a.child:work(folder);return
    began=time.monotonic();state_path=ROOT/'research/autonomy/state.json';s=read_json(state_path)
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Idle original case closure only')
    spent=sum(x['counted_execution_seconds'] for x in read_json(run/'attempts.json'))+read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    spent+=sum(read_json(p)['CPU_seconds'] for p in run.glob('CPU-terminal-completion-*/attempt.json'))
    limit=1800-spent-.5
    if not 2<limit<15:raise ValueError('Exact remaining original bound only')
    folder.mkdir(exist_ok=False);(folder/'controller-source.py').write_bytes(Path(__file__).read_bytes())
    lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x') as f:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RUN,'scope':'final bounded original CPU metadata seal'},f)
    s.update(active_run_id=RUN,active_job={'pid':os.getpid(),'run_id':RUN,'compute_kind':'cpu','limit_seconds':limit});atomic_json(state_path,s)
    code=None;child=None
    try:
        job=KillOnCloseJob()
        try:
            with (folder/'stdout.log').open('wb') as out,(folder/'stderr.log').open('wb') as err:
                child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-B',str(Path(__file__).resolve()),'--child'],cwd=ROOT,stdout=out,stderr=err,
                    env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'});job.assign(child.pid)
                try:code=child.wait(timeout=max(1,limit-(time.monotonic()-began)))
                except subprocess.TimeoutExpired:pass
        finally:
            job.close()
            if child and child.poll() is None:child.kill();child.wait(timeout=2)
    finally:
        elapsed=time.monotonic()-began;receipt=folder/'attempt.json'
        atomic_json(receipt,{'at':utcnow(),'complete':code==0,'CPU_seconds':elapsed,'prior_original_case_seconds':spent,
            'combined_original_raw_seconds':spent+elapsed,'original_same_case_ceiling_seconds':1800,'exit_code':code,'new_raw_GPU_optimizer':False})
        s=read_json(state_path);s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;ph=s['forward_phases']['PB1']
        ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        ph.setdefault('support_CPU_receipts',[]).append({'path':receipt.relative_to(ROOT).as_posix(),'sha256':sha256(receipt),'CPU_seconds':elapsed})
        s.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action='PB1 original final CPU seal '+str(code));atomic_json(state_path,s)
        if lock.exists() and read_json(lock)['pid']==os.getpid():lock.unlink()
        print({'complete':code==0,'CPU_seconds':elapsed,'combined_original_raw_seconds':spent+elapsed},flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
