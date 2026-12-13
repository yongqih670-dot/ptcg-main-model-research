"""Identity-fenced stop of the overbroad CPU-only stress cut, not a GPU case."""
import datetime,json,pathlib,shlex,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,save_new,sha
from fenced_terminal_support import CODE
def main():
    began=time.monotonic();case='framework-v9-20261108T054706Z-ebd9330d4e'
    folder=ROOT/'reports'/('job-'+case);p=read(folder/'REQUEST.json')
    assert p['kind']=='CPU' and p['worker']=='archive_tail_worker.py' and p['wire_fixture_no_cache']
    reason={'status':'STOP_REQUESTED_CPU_UNCACHED_STRESS_INCONCLUSIVE','case':case,
            'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'reason':'Disabling all original-byte reuse over-expanded this CPU fixture relative to ordinary archival. Mandatory remaining full-size evidence plus initial graph transfer can exceed1800s. Preserve partial real transport evidence and costs; do not call it an acceptance PASS.',
            'forward_difference':'Use ordinary independently full-hash verified original-byte cache for a new CPU-only zero-update archive-tail cut. No performance measurement, GPU, or scientific state adoption.',
            'original_protocol_sha256':sha(ROOT/'reports/CPU_TAIL_ACCEPTANCE_PROTOCOL.json'),'scientific_credit':0}
    save_new(ROOT/'reports/CPU_UNCACHED_STRESS_STOP_DECISION.json',reason)
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        result=subprocess.run(cmd,input=json.dumps({k:p[k] for k in ['case','suffix','worker','manifest_sha256','project_id']})+'\n',capture_output=True,text=True,timeout=30)
        (ROOT/'reports/CPU_UNCACHED_STRESS_STOP.stderr').write_text(result.stderr,encoding='utf-8')
        if result.returncode:raise RuntimeError('Exact CPU stop did not verify; keep original job lock')
        proof=json.loads(result.stdout)
        assert proof['case']==case and proof['terminal_proven'] and proof['empty_owned_cgroup']
        save_new(ROOT/'reports/CPU_UNCACHED_STRESS_STOP_PROOF.json',proof)
        print(json.dumps(proof))
    finally:
        save_new(ROOT/'reports/preparation-CPU-stress-fenced-stop.json',{'aggregation_id':'framework-v9-CPU-stress-fenced-stop','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
