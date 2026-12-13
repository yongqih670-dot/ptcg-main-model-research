"""Record direct approval for exactly one additional bounded CPU raw."""
from pathlib import Path
import sys,json,shutil
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s);p=s['forward_phases']['TR16']
assert not s.get('active_job') and not s.get('active_run_id') and len(p['engineering_run_ids'])==4 and p['raw_limits']['engineering_run_ids']==4
for name in ['research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md']:
 dst=D/'before-CPU-repair'/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(R/name,dst)
auth=R/'research/autonomy/authorizations/TR16-single-CPU-repair-raw-20261103.json';assert not auth.exists()
atomic_json(auth,{'at':utcnow(),'source':'Direct primary chat reply to call_fe28e64efc9c4986b8e4c2fd02593ed8/0',
 'user_answer':'允许补做这1个CPU验收raw并继续','scope':'Exactly one CPU-only reattachment/capacity acceptance raw, then existing authorized v68 continuation',
 'engineering_raw_max_before':4,'engineering_raw_max_after':5,'maximum_seconds':1800,'attempts_per_raw':1,
 'CPU_stage_hours_max_unchanged':13,'GPU_compute_used':False,'new_scientific_decisions':0,'optimizer_steps':0,
 'preserve_failed_raw':'20261103T042930Z_tr16-net-cpu_c80246','repair_review':p['CPU_repair_review'],
 'project139GPU60CPU_researchraw73_TR16GPU70_combined83_train9_eval3_unchanged':True,
 'all_final_reserves_sharing_capacity_science_and_sole_controller_boundaries_unchanged':True})
p['raw_limits']['engineering_run_ids']=5;p['CPU_repair_authority']=ref(auth)
p['next_segment_admission']='pending_single_authorized_CPU_repair_acceptance'
s.update(status='active',current_phase='TR16_authorized_CPU_repair_acceptance',updated_at=utcnow(),next_action='Run exactly one additional CPU engineering raw5, <=1800s/one attempt within13CPUh. Upon success activate reviewed transport/runtime and continue latest v68 to fixed1007152.')
atomic_json(R/'research/autonomy/state.json',s)
c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:f.write('\n\n2026-11-03 primary-chat CPU repair confirmation: "允许补做这1个CPU验收raw并继续". Only TR16 engineering raw maximum4->5, one additional CPU-only <=1800s/one-attempt case inside unchanged13CPUh. Failed raw4/fees and all prior limits remain; pass actual transport/capacity differences then directly resume accepted v68 under section24. Authority: authorizations/TR16-single-CPU-repair-raw-20261103.json.\n')
with (R/'AGENTS.md').open('a',encoding='utf-8') as f:f.write('\n2026-11-03 direct CPU repair supplement: TR16 engineering raw4->5 for exactly one CPU-only <=1800s/one-attempt acceptance within unchanged13CPUh; pass then continue v68. Other section24 boundaries unchanged.\n')
print(json.dumps({'authorized':True,'engineering_raw_max':5,'CPU_hours_max':13,'authority':ref(auth)}))
