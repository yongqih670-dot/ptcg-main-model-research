"""Forward-only activation; no effect without exact primary confirmation."""
import copy,json,os,pathlib,time
from round_scope import ROOT,PROJECT,read,sha,save,validate_authority
def proposed_policy(old,scope):
 if (old['budget']['cpu_job_wall_hours_max'],old['budget']['gpu_job_wall_hours_max'],old['budget']['cpu_job_wall_hours_reserved_final'],old['budget']['gpu_job_wall_hours_reserved_final'])!=(77+5/60,184,12,8):raise ValueError('Original cap/reserves changed; refresh exact combined proposal')
 result=copy.deepcopy(old);result['budget']['cpu_job_wall_hours_max']=scope['project_CPU_cap'];return result
def main():
 start=time.monotonic();scope=read(ROOT/'B4_SCOPE.json');a=read(ROOT/'B4_AUTHORITY.json');validate_authority(a,sha(ROOT/'B4_SCOPE.json'),scope)
 proposal=read(ROOT/'reports/BUDGET_PROPOSAL.json');policy_path=PROJECT/'research/autonomy/policy.json'
 if proposal['project_CPU_hours']!=scope['project_CPU_cap'] or proposal['round_CPU_seconds']!=scope['CPU_total_seconds_max'] or sha(policy_path)!=proposal['policy_before_sha256']:raise ValueError('Exact latest budget proposal and old policy required')
 if (PROJECT/'research/autonomy/job.lock').exists() or (ROOT/'reports/BUDGET_ACTIVATION.json').exists():raise ValueError('No concurrent activation or repeated scope activation')
 if read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['status']!='PASS':raise ValueError('New control delta not accepted')
 before=policy_path.read_bytes();old=read(policy_path);updated=proposed_policy(old,scope);backup=ROOT/'reports/before-activation';backup.mkdir();(backup/'policy.json').write_bytes(before);(backup/'state.json').write_bytes((PROJECT/'research/autonomy/state.json').read_bytes())
 temporary=PROJECT/'research/autonomy/policy.B4-forward.tmp'
 with temporary.open('x',encoding='utf-8') as f:json.dump(updated,f,indent=2,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace(temporary,policy_path);save(ROOT/'reports/BUDGET_ACTIVATION.json',{'status':'PRIMARY_CONFIRMED_FORWARD_CPU_ONLY_BUDGET_ACTIVATED','old_policy_sha256':sha(backup/'policy.json'),'new_policy_sha256':sha(policy_path),'authority_sha256':sha(ROOT/'B4_AUTHORITY.json'),'scope_sha256':sha(ROOT/'B4_SCOPE.json'),'only_changed_field':'budget.cpu_job_wall_hours_max','old_CPU':77+5/60,'new_CPU':scope['project_CPU_cap'],'old_original_bytes_retained':True,'state_unchanged':sha(backup/'state.json')==sha(PROJECT/'research/autonomy/state.json'),'science_credit':0})
 save(ROOT/'reports/preparation-budget-activation.json',{'aggregation_id':'framework-v22-budget-activation','kind':'CPU','charged_seconds':time.monotonic()-start,'science_credit':0})
if __name__=='__main__':main()
