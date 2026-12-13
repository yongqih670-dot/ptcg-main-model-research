"""Reviewable future fix preview only; do not edit or rerun frozen code."""
import difflib,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source=ROOT/'round_controller.py';old=source.read_text(encoding='utf-8')
new=old.replace('from round_scope import ROOT,PROJECT,read,sha,save,authority,protocol_check,latch\n','from round_scope import ROOT,PROJECT,read,sha,save,authority,protocol_check,latch\n# Bootstrap the production entry itself, before any archive consumer import.\nsys.path.insert(0,str(PROJECT))\n',1)
assert new!=old
patch=''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/round_controller.py',tofile='b/round_controller.py'))
target=ROOT/'reports/UNEXECUTED_CONTROLLER_BOOTSTRAP_FIX.patch'
with target.open('x',encoding='utf-8') as f:f.write(patch)
review={
 'status':'CONCENTRATED_REVIEW_CONTROLLED_CASE_STOPPED_NO_RETRY',
 'fixed_and_passed':[
  'V22 old-monitor import contamination fixed with explicit current module paths and SHA pins; clean/polluted-path/old-cached-module fresh processes checked',
  'V22 timer fixture directory fixed; total17s primary includes7s required archival, rather than subtracting CPU archival',
  'All38 original tests plus provenance check passed39/39 in20.75s, one final CPU attempt',
  'Formal authority/scope/local-remote validator layers reconciled to explicit primary human question',
  'CPU global79h14 forward activation only; V22198.75s charged against the same9480s envelope, no reset',
  'Fresh capacity and300-frame idle admission passed; real engineering PPO produced revisions172/173 and197original-byte ACKs',
  'Eight observed recovery descriptors generations0..7 have full local95-reference ACK graphs, with manifest original hashes verified; not a new cold/numeric acceptance'
 ],
 'new_confirmed_defect':{
  'component':'Production local controller entry / mandatory original verifier import context',
  'cause':'round_controller.py does not put PROJECT on sys.path. Its actual script entry has no ptcg_lab installation or PYTHONPATH. bounded_cpu_client.verify_original later imports ptcg_lab.archive_compressed. The CPU test bootstrap did put PROJECT on sys.path and therefore hid the missing production bootstrap.',
  'actual_evidence':'Fresh -P process with only the same controller directory added, importing round_controller and b4_archive, reports module_present:false; no source edits, GPU or SSH in this diagnosis.',
  'diagnosis_sha256':sha(ROOT/'reports/READONLY_CONTROLLER_IMPORT_DIAGNOSIS.json'),
  'not_claimed':'No claim that GPU numerics, monitoring, transport or the170min deadline independently failed. The project-owned GPU case was deliberately stopped before spending more on a known unfinishable mandatory archive path.'
 },
 'stop':{'one_B_case_started':True,'accepted_B_cases':0,'remaining_three_not_started':True,'exact_owned_unit_identity_rechecked_before_stop':True,'empty_cgroup_verified':True,'original_controlled_GPU_and_wrapper_errors_retained':True,'no_change_to_frozen_timing_or_implementation':True},
 'not_passed_or_unmeasured':[
  'Actual controller entry dependency/bootstrap gate',
  'Complete B first case full54-step PPO/two-cold/final-snapshot/native0 lifecycle',
  'Full-case monitoring coverage and normal-end bracketing of a completed B case',
  'Frozen mandatory archival under the original timed controller entry',
  'B four-case15pct performance and all cross-case auxiliary gates',
  'Formal framework enablement'
 ],
 'failure_retention_only':{'description':'After failure, a separate read-only archival wrapper explicitly adds PROJECT to read and retain failed originals. This wrapper does not repair/restart the stopped controller, reset its timer, admit another GPU or make the case a valid performance observation. Its CPU fees remain in the same approved envelope.','maximum_case_seconds':2100,'each_authenticated_job_seconds':1800,'each_request_seconds':600},
 'future_fix_preview':str(target),'preview_sha256':sha(target),'preview_not_applied_or_tested':True,
 'required_before_any_future_execution':[
  'An explicit later decision is needed for any new or replacement GPU cohort; current STOP_LOSS remains permanent.',
  'In a new local source version, bind and test the real controller launch context, not only a harness that injects PROJECT.',
  'A fresh script-equivalent process must resolve the original verifier to its pinned file/SHA and verify one real retained ACK before any GPU admission.',
  'Keep complete affected control-chain coverage, all old failures/fees, shared9480s accounting unless separately revised, original thresholds and final reserves.'
 ],
 'original_V13_V15_V18_V20_evidence_valid_and_reused_unchanged':True,
 'no_new_goal_chat_agent_heartbeat_science_or_replacement_round':True
}
with (ROOT/'reports/CONCENTRATED_POSTMORTEM.json').open('x',encoding='utf-8') as f:json.dump(review,f,indent=2,ensure_ascii=False)
print(json.dumps({'status':review['status'],'preview_only':True}))
