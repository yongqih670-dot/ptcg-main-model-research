"""Fresh read-only inventory and measured remaining-endpoint quota review."""
from pathlib import Path
import ast,importlib.util,json,math,os,shutil,stat,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/transport-recovery-20261103'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16'];rid=phase['latest_full_state_source']
 assert rid=='20261102T234335Z_tr16-s002_45497b' and phase['actual_unique']==520633 and not s.get('active_job')
 cfg=read_json(R/'runs'/rid/'config.json');lease=read_json(R/'runs'/rid/'remote-job.json')
 code='P='+repr({'lease':lease})+r'''
import os,json,shutil,signal,subprocess
from pathlib import Path
signal.alarm(50)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005 and not r.is_symlink()
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
profile=json.loads((r/'.ptcg-storage.json').read_text());assert profile['hard_max_bytes']==192*2**30 and profile['warning_bytes']==160*2**30
fence=json.loads((r/'control/lease.json').read_text());assert (fence['run_id'],fence['lease_epoch'],fence['unit'])==(P['lease']['run_id'],P['lease']['lease_epoch'],P['lease']['unit'])
out=subprocess.run(['systemctl','--user','show',fence['unit'],'-p','ActiveState','-p','SubState','-p','ControlGroup','-p','InvocationID','-p','ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10).stdout
props=dict(row.split('=',1) for row in out.splitlines() if '=' in row)
assert props['InvocationID']==P['lease']['identity']['invocation_id'] and props['ExecMainStartTimestampMonotonic']==P['lease']['identity']['start_monotonic']
assert props['ActiveState']=='failed' and not props['ControlGroup']
def size(root):
 assert root.resolve()==root and root.stat().st_uid==1005 and not root.is_symlink()
 return sum((Path(d)/n).lstat().st_size for d,_,names in os.walk(root,followlinks=False) for n in names)
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.free,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
mounts={}
for path in [r,old]:
 mounts[str(path)]=subprocess.run(['findmnt','-T',str(path),'-n','-o','TARGET,SOURCE,FSTYPE'],capture_output=True,text=True,check=True,timeout=5).stdout.strip()
print(json.dumps({'project_logical_bytes':{str(r):size(r),str(old):size(old)},'physical_free_bytes':shutil.disk_usage(r).free,
 'mounts':mounts,'profile':profile,'lease_terminal_verified':True,'service_properties':props,
 'authorized_GPU_snapshot':[line for line in gpu.splitlines() if line.split(',')[0].strip() in ('4','5','6','7')]}))
'''
 x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=60)
 if x.returncode:raise RuntimeError(x.stderr[-1500:])
 server=json.loads(x.stdout)
 tree=ast.parse((R/'scripts/run_experiment.py').read_text(encoding='utf-8-sig'))
 fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='artifact_gib')
 env={'ROOT':R,'os':os,'stat':stat,'Path':Path};exec(compile(ast.Module(body=[fn],type_ignores=[]),'artifact_counter','exec'),env)
 capacity={'local_project_GiB':env['artifact_gib'](),'local_physical_free_GiB':shutil.disk_usage(R).free/2**30,'server':server}
 atomic_json(D/'FRESH_CAPACITY.json',dict(capacity,at=utcnow()))
 previous=read_json(D.parent/'clock-recovery-20261103/RECOVERED_SEGMENTS.json')
 clock=read_json(R/'runs'/rid/'remote-results/active-clock-server.json')
 gpu_adjust=read_json(D/'STOP_TAIL_GPU_ACCOUNTING.json')
 support=sum(read_json(R/v['path'])['CPU_support_seconds'] for v in phase['terminal_recovery_postflight_CPU_history'] if read_json(R/v['path'])['same_scientific_raw']==rid)
 counted=clock['counted_execution_seconds']+gpu_adjust['final_publication_to_main_exit_seconds_conservatively_added']+support
 row={'run_id':rid,'actual_unique':520633,'counted_execution_seconds':counted,
  'wall_seconds':counted+clock['verified_wait_seconds'],'verified_shared_wait_seconds':clock['verified_wait_seconds'],
  'waiting_identity_verified':True,'terminal_verified':True,'complete_archive_ACK':True,'two_recovery_points_verified':True,
  'append_only_terminal_CPU_support_seconds':support,'latest_state_proof':phase['latest_full_state_audit']}
 segments=previous+[row];atomic_json(D/'RECOVERED_SEGMENTS.json',segments)
 prep=R/'research/autonomy/preparations/TR16-volume-600000-20261102';plan=read_json(prep/'STAGE_PLAN.json')
 spec=importlib.util.spec_from_file_location('tr16_review_admission',prep/'admission.py');admission=importlib.util.module_from_spec(spec);spec.loader.exec_module(admission)
 forecast=admission.forecast(plan,s['budget_used'],capacity,segments)
 prediction=forecast['predicted_remaining_train_GPU_hours'];needed=math.ceil(prediction/8)
 gpu_stage=phase['GPU_hours_max']-(s['budget_used']['gpu_job_wall_hours']-phase['baseline_budget_used']['gpu_job_wall_hours'])
 gpu_project=forecast['project_ordinary_remaining_GPU_hours'];margin=forecast['predicted_with_margin_GPU_hours']
 stage_deficit=max(0,margin-gpu_stage);project_deficit=max(0,margin-gpu_project)
 more_gpu=math.ceil(max(stage_deficit,project_deficit))
 slots=6-len(phase['training_run_ids']);server_gib=sum(server['project_logical_bytes'].values())/2**30
 candidate={'requires_direct_user_confirmation':True,'automatic_activation':False,
  'GPU_hours_to_add_to_project_and_TR16':more_gpu,
  'project_GPU_max_hours':120+more_gpu,'TR16_GPU_max_hours':phase['GPU_hours_max']+more_gpu,
  'TR16_combined_hours_max':phase['combined_hours_max']+more_gpu,
  'TR16_training_raw_max':2+needed,'research_project_raw_max':70+max(0,needed-slots),
  'TR16_engineering_raw_max':4,'engineering_addition_reason':'One finite CPU transport disconnect/identity/deadline and new capacity difference acceptance; no AMP or scientific updates.',
  'server_hard_GiB':240,'server_warning_GiB':200,'local_hard_GiB':240,'local_warning_GiB':200,
  'project_CPU_max_hours':60,'TR16_CPU_max_hours':13,'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},
  'new_attempt_retry_allowance':0,'segment_net_hours_max':8,'hard_safety_hours_max':24,'physical_free_GiB_min':20,
  'fixed_absolute_target':1007152,'remaining_effective_unique':486519,'scope':'Same TR16/PPO/frozen-self opponent/precision; latest v68 only. No other stage.'}
 result={'at':utcnow(),'actual_unique':520633,'TR16_new_unique':113481,'pending_excluded':6430,
  'current_limits_active_unchanged':True,'capacity':ref(D/'FRESH_CAPACITY.json'),'segments':ref(D/'RECOVERED_SEGMENTS.json'),
  'forecast':forecast,'remaining_training_raw':slots,'available_training_net_hours':slots*8,
  'point_estimate_remaining_training_raw':needed,'remaining_raw_time_gap_hours':max(0,prediction-slots*8),
  'required_rate_for_current_raw':486519/(slots*8*3600),'stage_GPU_remaining_hours':gpu_stage,
  'project_GPU_deficit_with_existing_margin_hours':project_deficit,'stage_GPU_deficit_with_existing_margin_hours':stage_deficit,
  'forecast_local_end_GiB':capacity['local_project_GiB']+needed*12,
  'forecast_server_end_GiB':server_gib+needed*16,
  'candidate':candidate,'next_training_admitted':False}
 atomic_json(D/'QUOTA_AND_CAPACITY_REVIEW.json',result)
 print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
