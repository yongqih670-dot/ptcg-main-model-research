"""Finite sequence through existing runner; no new controller, retry or science.

Used only after the first accepted case. Each next case is registered only
after the preceding case has returned and passed the normal full collector.
Any failure or user stop ends this script without starting another case.
"""
from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
order=['baseline4-0','candidate4-0','candidate4-1','baseline4-1']
def registry():
    s=read_json(ROOT/'research/autonomy/state.json');r=s['engineering_scopes']['framework_efficiency_v2']
    assert s['active_job'] is None and s['active_run_id'] is None
    assert s['status']=='stopped_by_user' and s['forward_phases']['TR12']['no_further_training']
    assert r['active'] and not r['completed'] and not r.get('user_stop')
    assert r.get('completed_performance_cases',[])==order[:len(r.get('completed_performance_cases',[]))]
    return r
def command(script,*args):
    argv=[sys.executable,'-B',str(ROOT/'scripts'/script),*map(str,args)]
    if script=='launch_framework_v2_with_cache.py':
        label=str(args[args.index('--label')+1]);folder=OUT/'rotation-driver-logs';folder.mkdir(exist_ok=True)
        log=folder/(label+'.log')
        with log.open('x',encoding='utf-8') as stream:
            result=subprocess.run(argv,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
        if result.returncode:raise RuntimeError(f'Case failed; no next case started. Inspect {log}')
    else:subprocess.run(argv,cwd=ROOT,check=True)
r=registry();assert r['completed_performance_cases']==['baseline4-0']
for case in order[1:]:
    r=registry();assert case==order[len(r['completed_performance_cases'])]
    kind,repeat=case.rsplit('-',1)
    command('register_framework_v2_performance.py','--case',kind,'--repeat',repeat,
        '--reuse-inputs-from','20261029T151718Z_framework-v2-network-baseline4-0-repair1_e7d29e')
    config=OUT/f'performance-{case}.config.json'
    print({'starting_only_frozen_engineering_case':case,'no_automatic_failure_retry':True},flush=True)
    command('launch_framework_v2_with_cache.py','--config',config,'--label',f'framework-v2-network-{case}','--wall-seconds','4800')
    r=registry();run_id=r['run_ids'][-1]
    command('collect_framework_v2_performance.py','--run',run_id)
    r=registry();assert r['completed_performance_cases'][-1]==case
    print({'frozen_engineering_case_collected':case,'run_id':run_id},flush=True)
print({'all_four_frozen_cases_collected':True,'formal_training_route_enabled':False},flush=True)
