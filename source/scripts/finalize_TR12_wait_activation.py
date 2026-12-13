"""Complete the existing hash-bound policy amendment and prepared segment binding."""
import sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job,activation_protected_hashes
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.active_clock import AUTH
start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
folder=ROOT/'research/autonomy/activations/TR12-wait-exemption-20261028'
out=folder/'complete-receipt.json';assert not out.exists()
ref=lambda p:{'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
parent=s['research_stage']['activation_receipt'];assert parent=='research/autonomy/activations/TR12-volume-320768-20261028/receipt.json'
before=activation_protected_hashes(ROOT,parent)
policy=read_json(ROOT/'research/autonomy/policy.json')
policy['activation']['TR12_shared_wait_amendment_receipt']=out.relative_to(ROOT).as_posix()
atomic_json(ROOT/'research/autonomy/policy.json',policy)
receipt={'at':utcnow(),'status':'complete','cycle_id':s['research_stage']['cycle_id'],
    'authority':AUTH,'parent_activation_receipt':parent,'parent_activation_receipt_sha256':sha256(ROOT/parent),
    'policy_sha256':sha256(ROOT/'research/autonomy/policy.json'),'implementation_and_original_byte_backups':ref(folder/'receipt.json'),
    'historical_counters_and_protection_chain_preserved':True}
atomic_json(out,receipt);s['research_stage']['activation_receipt']=out.relative_to(ROOT).as_posix()
assert activation_protected_hashes(ROOT,s['research_stage']['activation_receipt'])==before
pr=ROOT/'research/autonomy/preregistrations/TR12.json'
backup=ROOT/'research/autonomy/activations/TR12-volume-320768-20261028/prereg-before-segment-002.json'
ledger=s['research_stage']['hypotheses']['TR12']
assert ledger['preregistration_sha256']==sha256(backup)
cfg=read_json(ROOT/'configs/TR12/segment-002.json');plan=read_json(pr)
assert canonical_hash(cfg) in plan['config_hashes'] and cfg['source_run_id']==s['forward_phases']['TR12']['training_run_ids'][-1]
ledger['preregistration_sha256']=sha256(pr)
validate_activation(ROOT,policy,s);validate_stage_job(ROOT,cfg,policy,s,True,False)
elapsed=time.monotonic()-start+1.7201215+.4329215
s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_WAIT_POLICY_RECEIPT_CHAIN_AND_SEGMENT_BINDING',
    'budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'GPU_probe_seconds':1.7201215,
    'failed_incomplete_activation_binding_command_seconds':.4329215,'evidence':ref(out)})
s['current_goal_revision_receipt']=ref(out);s['updated_at']=utcnow();atomic_json(sp,s)
cp=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cp)
c.update(at=utcnow(),budget_snapshot=s['budget_used'],TR12_wait_clock_activation=ref(out));atomic_json(cp,c)
print({'activation_chain_complete':True,'prepared_segment_binding_complete':True,'receipt':ref(out)})
