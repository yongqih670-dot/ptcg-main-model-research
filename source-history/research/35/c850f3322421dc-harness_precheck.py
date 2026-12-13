"""Cheap development check before the one final integration attempt."""
import json,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from round_scope import save,read

def main():
    start=time.monotonic();number=len(list((ROOT/'reports').glob('PRECHECK-*.json')));record=ROOT/'reports'/('PRECHECK-'+str(number)+'.json')
    fees=sum(read(p)['charged_seconds'] for p in (ROOT/'reports').glob('preparation-*.json'))
    if fees+120>900:raise TimeoutError('Local repair total900s reserve')
    script='import sys,unittest;sys.path.insert(0,'+repr(str(ROOT))+');import cpu_integration as m; names=["test_current_module_provenance_in_fresh_processes","test_compute_save_cold_stdin_ACK_normal_exit_and_stream_replay","test_failure_classification_and_timer_contains_archive"]; r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(m.Integration(n) for n in names));sys.exit(not r.wasSuccessful())'
    result=None
    try:
        result=subprocess.run([sys.executable,'-I','-B','-c',script],capture_output=True,text=True,timeout=60,env={**os.environ,'CUDA_VISIBLE_DEVICES':''})
        save(record,{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'kind':'LOW_COST_DEVELOPMENT_PRECHECK_NOT_FINAL_ACCEPTANCE','seconds':time.monotonic()-start})
        print(result.stderr);sys.exit(result.returncode)
    finally:save(ROOT/'reports'/('preparation-precheck-'+str(number)+'.json'),{'aggregation_id':'framework-v23-precheck-'+str(number),'kind':'CPU','charged_seconds':time.monotonic()-start,'native_exit':None if result is None else result.returncode,'science_credit':0})
if __name__=='__main__':main()
