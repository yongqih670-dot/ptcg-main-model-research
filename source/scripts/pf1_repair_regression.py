"""Targeted regressions for the two observed PF1 execution defects."""
from pathlib import Path
import ast,copy,json,math,sys,time,types
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab import server_workspace as sw
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'

def check_cache():
    clock=[0.];calls=[0];profile={'authority_canonical_sha256':'PF1-targeted-regression','project_id':'fixture','retained_roots':[]}
    def scan(root):calls[0]+=1;clock[0]+=9.67;return 1000
    sw._capacity_cache.clear()
    with patch.object(sw,'logical_bytes',scan),patch.object(sw.time,'monotonic',lambda:clock[0]):
        a=sw.observed_bytes(Path('.'),profile,completion_cache=True);assert calls[0]==1 and not a[2] and a[0]>=1000+256*2**20+9.67*8*2**20
        clock[0]=19.66;b=sw.observed_bytes(Path('.'),profile,completion_cache=True);assert calls[0]==1 and b[2] and b[0]==a[0]
        clock[0]=19.67;c=sw.observed_bytes(Path('.'),profile,completion_cache=True);assert calls[0]==2 and not c[2]
        clock[0]=100.;sw._capacity_cache.clear();calls[0]=0;sw.observed_bytes(Path('.'),profile);clock[0]=110.01;sw.observed_bytes(Path('.'),profile);assert calls[0]==2
    sw._capacity_cache.clear();return {'completion_cache_valid_for_exact10seconds':True,'scan_growth_conservatively_accounted_at8MiBps':True,'legacy_mode_semantics_unchanged':True}

def check_actual_loop():
    # Execute the real worker's collection/PPO dispatch loop with native calls
    # replaced by complete BO3 fixtures. Stop at the first actual PPO audit.
    source=ast.parse((ROOT/'scripts/pf1_train_worker.py').read_text('utf-8'));run=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='run');block=next(n for n in ast.walk(run) if isinstance(n,ast.While) and isinstance(n.test,ast.Constant) and n.test.value is True)
    code=compile(ast.fix_missing_locations(ast.Module(body=[block],type_ignores=[])),'PF1_actual_dispatch_loop','exec')
    class FirstAudit(Exception):pass
    class Pub:
        phase='boundary'
        def progress(self,*a,**k):pass
    class Stream:
        def state(self):return 'sampler'
        choose=None
    observed=[]
    for engineering,arm,version,amended,expected_minimum in [(False,'S3',0,False,8192),(False,'S3',1,True,8192),(False,'S4',0,True,1),(True,'S4',0,False,128)]:
        state={'partial_PPO':None,'pending':[],'cursor':0,'version':version,'model_revision':0,'rollouts_manifest':[],'sampled_decisions':0}
        count=[0]
        def collect(*a,**k):count[0]+=1;return [{'round':1,'decisions':[{} for _ in range(172)]}],{}
        def audit(model,pending,*a):assert len(pending)>=expected_minimum;raise FirstAudit
        env={'state':state,'engineering':engineering,'arm':arm,'p':{'matched_startup_amendment':True} if amended else {'work_deadline_unix':time.time()+60},'stop':[False],'time':time,'health':lambda:None,'features':types.SimpleNamespace(),'random':__import__('random'),'panel':[{'weight':1,'files':{}}],'capture_rng':lambda:'RNG','restore_rng':lambda x:None,'create_agent':lambda *a:None,'ROOT':ROOT,'stream':Stream(),'pub':Pub(),'engine':None,'sampler':None,'deck':[],'collect_series':collect,'store_rollout':lambda *a:{'fixture':True},'job':ROOT,'output':ROOT,'atomic_json':lambda *a:None,'collected':0,'audit_recurrent_rollout':audit,'model':None}
        env['p']['work_deadline_unix']=time.time()+600
        env['control']=types.SimpleNamespace(wait_seconds=0.)
        try:exec(code,env)
        except FirstAudit:pass
        else:raise AssertionError('Real loop did not reach an audit')
        assert count[0]==(math.ceil(8192/172) if expected_minimum==8192 else 1)
        observed.append({'engineering':engineering,'arm':arm,'source_version':version,'startup_amendment':amended,'complete_BO3_before_first_audit':count[0],'pending_at_audit':len(state['pending'])})
    return observed

def main():
    began=time.monotonic();s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'];cache=check_cache();dispatch=check_actual_loop()
    result={'at':utcnow(),'accepted':True,'metadata_cache':cache,'actual_worker_dispatch':dispatch,'no_GPU_no_native_no_optimizer_steps':True,'original_8192_rule_repaired':True,'proposed_common_one_BO3_startup_not_authorized_by_this_CPU_test':True,'unchanged_PPO_math':{'path':'ptcg_lab/tr17_rl_core.py','sha256':sha256(ROOT/'ptcg_lab/tr17_rl_core.py')},'no_frozen_strength_gate_relaxed':True}
    path=BASE/'ROLLOUT_AND_METADATA_CPU_REPAIR_ACCEPTED.json'
    if path.exists():path=BASE/('ROLLOUT_AND_METADATA_CPU_REPAIR_ACCEPTED-'+str(time.time_ns())+'.json')
    atomic_json(path,result);elapsed=time.monotonic()-began;h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['support_costs'].append({'at':utcnow(),'kind':'actual_dispatch_and_metadata_cache_regressions','seconds':elapsed});atomic_json(ROOT/'research/autonomy/state.json',s);print(json.dumps(result))
if __name__=='__main__':main()
