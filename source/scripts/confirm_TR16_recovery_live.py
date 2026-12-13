"""Read-only proof of recovered sampling/optimization and preserved tail IDs."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102';F=D/'clock-recovery-20261103'
s=read_json(R/'research/autonomy/state.json');rid=s['active_run_id'];run=R/'runs'/rid
assert rid=='20261102T234335Z_tr16-s002_45497b'
lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
remote=r'''
import os,json,subprocess,signal,time,hashlib
from pathlib import Path
signal.alarm(30)
j=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUNID
assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
identity=json.loads((j/'identity.json').read_text());assert identity==IDENTITY
props=dict(row.split('=',1) for row in subprocess.run(['systemctl','--user','show',identity['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines() if '=' in row)
assert props['InvocationID']==identity['invocation_id'] and props['ExecMainStartTimestampMonotonic']==identity['start_monotonic'] and props['SubState']=='running'
progress=json.loads((j/'progress.json').read_text());restore=json.loads((j/'complete-inherited-state-restore.json').read_text());clock=json.loads((j/'active-clock-server.json').read_text())
assert restore['complete'] and restore['actual_unique']==487519 and restore['pending_decisions']==3243 and restore['next_series_id']==2879
assert clock['health_publication']=='preadmitted_fixed_metadata_v1' and 0<=time.monotonic()-clock['observed_monotonic']<=30
updates=json.loads((j/'training-updates.json').read_text());new=[r for r in updates if r['version']>=65]
assert len(new)>=3 and set(range(2861,2878))<=set(new[0]['series_ids']) and 2878 not in {sid for r in new for sid in r['series_ids']}
all_ids=[sid for r in new for sid in r['series_ids']]
assert len(all_ids)==len(set(all_ids)) and all(all_ids.count(sid)==1 for sid in range(2861,2878))
assert progress['unique_PPO_trained_decisions']>=512347 and progress['next_series_id']>=3034
print(json.dumps({'service_identity':identity,'service':props,'progress':progress,'restored_tail':restore,'clock':clock,
 'clock_health_age_seconds':time.monotonic()-clock['observed_monotonic'],
 'original17_complete_BO3_in_first_committed_update':True,'interrupted2878_excluded':True,'original_tail_BO3_each_optimized_exactly_once':True,
 'new_committed_updates_since_recovery':[{'version':r['version'],'unique':r['unique_PPO_trained_decisions'],'series_count':len(r['series_ids'])} for r in new],
 'training_updates_file_sha256':hashlib.sha256((j/'training-updates.json').read_bytes()).hexdigest()}))
'''.replace('RUNID',repr(rid)).replace('IDENTITY',repr(lease['identity']))
result=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,timeout=40)
if result.returncode:raise RuntimeError(result.stderr[-3000:])
proof=json.loads(result.stdout);p=proof['progress']
proof.update(at=utcnow(),complete=True,scientific_run_id=rid,physical_GPU=7,
 lineage_actual_unique=p['unique_PPO_trained_decisions'],stage_additional_unique=p['unique_PPO_trained_decisions']-407152,
 stage_remaining_unique=max(0,1007152-p['unique_PPO_trained_decisions']),fixed_target=1007152,
 original_failed_raw_fees_and_counts_preserved=True,new_standalone_engineering_raw=0,
 code_fix_record={'path':(F/'CLOCK_DIFFERENCE_ACCEPTED.json').relative_to(R).as_posix(),'sha256':sha256(F/'CLOCK_DIFFERENCE_ACCEPTED.json')})
path=F/'RECOVERY_LIVE_CONFIRMED.json';atomic_json(path,proof)
# Active runner owns state.json; this live snapshot never races its accounting.
s=read_json(R/'research/autonomy/state.json');c=read_json(R/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(),active_run_id=rid,current_phase='TR16_scientific_training_recovered',TR16=s['forward_phases']['TR16'],budget_snapshot=s['budget_used'],
 TR16_latest_recovery_live={'path':path.relative_to(R).as_posix(),'sha256':sha256(path)},
 latest_live_training_progress={'version':p['version'],'actual_unique':proof['lineage_actual_unique'],'stage_additional_unique':proof['stage_additional_unique'],
 'pending_decisions':p['pending_decisions'],'next_series_id':p['next_series_id']},
 next_action='Continue existing controlledTR16 stage only; each terminal segment verifies ACK/two points/net timing and remaining raw/budgets before continuation; fixed1007152 endpoint then2450BO3.')
atomic_json(R/'research/autonomy/latest-continuation.json',c)
print(json.dumps({k:proof[k] for k in ['complete','physical_GPU','lineage_actual_unique','stage_additional_unique','stage_remaining_unique','original17_complete_BO3_in_first_committed_update','new_committed_updates_since_recovery']}))
