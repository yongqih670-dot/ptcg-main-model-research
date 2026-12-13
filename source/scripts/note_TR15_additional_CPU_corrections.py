from pathlib import Path
import sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
rows=[]
for rid,name in [('20261101T145445Z_tr15-native-v41-selfplay-difference_bb4c1e','repairs/001-native-process-identity/executor-CPU-accounting.json'),
 ('20261101T145839Z_tr15-native-v41-selfplay-difference-repair-001_8cd807','repairs/002-native-admission/executor-CPU-accounting.json')]:
 a=read_json(R/'runs'/rid/'attempts.json')[-1];p=D/name;c=read_json(p)
 assert c['charged'] and c['CPU_job_seconds']>=a['seconds']
 rows.append({'run_id':rid,'CPU_seconds_delta':-a['seconds'],'unchanged_original_receipt':{'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}})
p=D/'recovery-20261102/ADDITIONAL_CPU_CORRECTIONS_PENDING.json';assert not p.exists()
atomic_json(p,{'at':utcnow(),'status':'pending_idle_application','reason':'Same already-fixed coordinator failure-accounting path in the two earlier zero-update attempts.',
 'CPU_seconds_delta':sum(x['CPU_seconds_delta'] for x in rows),'rows':rows,'GPU_costs_and_failed_raw_attempts_unchanged':True,
 'root_state_not_mutated_while_runner_active':True})
print({'pending_CPU_correction_seconds':sum(x['CPU_seconds_delta'] for x in rows),'root_budget_stays_conservative':True})
