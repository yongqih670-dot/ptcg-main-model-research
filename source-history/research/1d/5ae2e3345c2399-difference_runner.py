"""Exactly one controlled CPU integration attempt, <=300s including cleanup."""
import json,os,subprocess,sys,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from round_scope import PROJECT,read,save

def main():
    marker=ROOT/'reports/CPU_INTEGRATION_START.json';lock=PROJECT/'research/autonomy/job.lock'
    if marker.exists() or lock.exists() or (ROOT/'reports/STOP_LOSS.json').exists():raise RuntimeError('No repeat/concurrent controlled CPU check')
    if sum(read(p)['charged_seconds'] for p in (ROOT/'reports').glob('preparation-*.json'))+420>900:raise TimeoutError('Local repair900s with300s check and120s closure reserve')
    if psutil.virtual_memory().available<8*2**30:raise MemoryError('Original8GiB reserve')
    owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':'framework-v23-one-CPU-integration','kind':'CPU_integration','science_credit':0}
    save(lock,owner);start=time.monotonic();save(marker,{'maximum_seconds':300,'attempt':1,'no_GPU':True,'started_unix':time.time()})
    result=None;error=None
    try:
        env={**os.environ,'CUDA_VISIBLE_DEVICES':'','PYTHONDONTWRITEBYTECODE':'1'}
        with (ROOT/'reports/CPU_INTEGRATION.stdout').open('xb') as out,(ROOT/'reports/CPU_INTEGRATION.stderr').open('xb') as err:
            result=subprocess.run([sys.executable,'-B',str(ROOT/'cpu_integration.py')],stdout=out,stderr=err,env=env,timeout=290)
        if result.returncode or read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['status']!='PASS':raise RuntimeError('CPU control-chain integration failed: stop this authorized round')
        print(json.dumps({'status':'CPU_CONTROL_CHAIN_PASS','checks':read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['checks'],'seconds':time.monotonic()-start}),flush=True)
    except BaseException as exc:
        error=exc
        if not (ROOT/'reports/STOP_LOSS.json').exists():save(ROOT/'reports/STOP_LOSS.json',{'status':'CPU_INTEGRATION_FAILED_STOP_NO_GPU','error':str(exc),'type':type(exc).__name__,'no_retry_or_replacement_round':True})
        raise
    finally:
        save(ROOT/'reports/preparation-CPU-integration.json',{'aggregation_id':'framework-v23-one-CPU-integration','kind':'CPU','charged_seconds':time.monotonic()-start,'maximum_seconds':300,'attempt':1,'native_exit':None if result is None else result.returncode,'error':None if error is None else str(error),'science_credit':0})
        if read(lock)==owner:lock.unlink()
if __name__=='__main__':main()
