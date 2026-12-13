"""Separate bounded component work; never reopens a B round or science run."""
import hashlib,json,pathlib,shutil,time,datetime
R=pathlib.Path(__file__).resolve().parent
P=R.parents[4]
V=R.parent/'v16_20261108_B4_forward'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def main():
    (R/'reports').mkdir(exist_ok=True)
    policy=json.loads((P/'research/autonomy/policy.json').read_text(encoding='utf-8'))
    state=json.loads((P/'research/autonomy/state.json').read_text(encoding='utf-8'))
    parent=V/'reports/FINAL_COST_LEDGER.json';cost=json.loads(parent.read_text(encoding='utf-8'))
    assert json.loads((V/'FINAL_ACCEPTANCE.json').read_text(encoding='utf-8'))['no_active_job']
    budget=policy['budget'];used=state['budget_used'];pending=cost['cumulative_pending_hours']
    remaining={k:(budget[k.lower()+'_job_wall_hours_max']-budget[k.lower()+'_job_wall_hours_reserved_final']-used[k.lower()+'_job_wall_hours']-pending[k])*3600 for k in ('CPU','GPU')}
    assert remaining['CPU']>=1800 and remaining['GPU']>=1200
    assert state['active_run_id'] is None and state['active_job'] is None
    bindings={str(p.relative_to(P)):sha(p) for p in [P/'research/autonomy/policy.json',P/'research/autonomy/state.json',parent,V/'FINAL_ACCEPTANCE.json']}
    for name in ('idle_gpu_sensor.py','shared_gpu_policy.py'):
        dest='sensor_reference.py' if name=='idle_gpu_sensor.py' else name
        shutil.copyfile(V/name,R/dest)
        bindings[str((V/name).relative_to(P))]=sha(V/name)
    save(R/'SCOPE.json',{'schema':1,'status':'COMPONENT_DIAGNOSIS_ONLY','created_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'authority_source_kind':'app_delegated_user_instruction','source_chat':'00000000-0000-0000-0000-71defd97d195',
      'relayed_human_text':'根据分析指挥主对话完成任务','source_readback':'ephemeral threads do not support thread/turns/list; relay preserved as relay, not primary numeric approval',
      'design_tightened_caps_not_human_numeric_quote':{'CPU_seconds':1800,'one_GPU_attempt_whole_seconds':1200},
      'existing_ordinary_budget_remaining_seconds':remaining,'no_global_cap_revision':True,
      'scope':'Offline V16 diagnosis, bounded process fault injection, at most one isolated GPU monitoring-load validation after pass; archive, independent audit, cost and readiness only.',
      'no_B4_or_full8335_PPO_or_science_or_formal_activation':True,'all_old_fees_originals_retained':True,
      'single_attempt_failure_stops':True,'GPU_index':4,'GPU_uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e',
      'maximum_observation_age_seconds':5,'minimum_coverage':.99,'single_command_timeout_seconds':2,
      'fresh_resampling_max':1,'local_and_server_hard_GiB':240,'free_disk_reserve_GiB':20,
      'bindings':bindings})
    save(R/'reports/CPU-bootstrap.json',{'kind':'CPU','seconds':120,'method':'Conservative allowance for compact source/state/authority/budget reads, copying and code-adoption checks; actual tools far below allowance; no GPU work','science_credit':0})
    print(json.dumps({'remaining_seconds':remaining,'scope_sha256':sha(R/'SCOPE.json'),'parent_fee_sha256':sha(parent)}))
if __name__=='__main__':main()
