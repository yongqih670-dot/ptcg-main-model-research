"""Register the precise failed-source audit; old evidence and counters stay intact."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr13_acceptance_reuse import scientific_sources
from scripts.execute_TR13 import register_config,DEST
ROOT=Path(__file__).resolve().parents[1];d=DEST/'timeout-repair';s=read_json(ROOT/'research/autonomy/state.json');phase=s['forward_phases']['TR13']
assert not s.get('active_run_id') and not s.get('active_job')
phase['raw_limits']['engineering_run_ids']=9 # One targeted GPU/official-clock check plus the required failed-source CPU audit.
atomic_json(ROOT/'research/autonomy/state.json',s)
basis=phase['acceptance_reuse'];sources=scientific_sources(ROOT)
changed=[k for k in sources if sources[k]!=basis['document']['scientific_sources'][k]]
assert changed==['ptcg_lab/rl_collector.py']
runtime=['ptcg_lab/rl_engine_worker.py','ptcg_lab/engine_maintenance.py','ptcg_lab/archive_outbox.py']
rid=phase['recovery_required_from_positive_updates']['run_id'];run=ROOT/'runs'/rid
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
registration={'at':utcnow(),'source_run_id':rid,'basis_certificate':basis['reference'],'allowed_core_changes':changed,
 'new_scientific_sources':sources,'new_runtime_sources':{n:sha256(ROOT/n) for n in runtime},
 'recovery_index_sha256':sha256(run/'remote-results/recovery-v2.json'),
 'source_terminal':ref(run/'remote-terminal.json'),'last_unfinished_BO3':795,
 'official_timeouts_unchanged':{'actTimeout':0,'runTimeout':6000,'bo':3,'version':2},
 'mechanism':'Collector control/checkpoint work was inside the official proxy action wait. Explicit maintenance handshakes move this work between env.step calls; the official run clock remains live.',
 'metadata_IO_fix':'Per-recovery queue records are validated once; unchanged ticket cache includes inode/size/mtime/ctime/UID/mode. Artifact hashes and ACK rules unchanged.',
 'diagnostic_evidence':[ref(DEST/'TIMEOUT-official-source-and-diagnostics.json'),ref(DEST/'TIMEOUT-agent-clock-evidence.json')],
 'scoped_local_tests':['test_TR13_engine_maintenance.py PASS','test_TR13_outbox_batch.py PASS'],
 'mandatory_remaining':'CPU full newest-state and all new archive verification, then one fresh GPU exact restore and one official complete BO3 with maintenance windows. No whole-suite rerun.'}
path=d/'TARGETED_DIFFERENCE.json';assert not path.exists();atomic_json(path,registration)
config={'job_kind':'compact_audit','audit_variant':'tr13_full_archive','hypothesis_id':'TR13_FAILURE_RECOVERY','budget_hypothesis_id':'TR13',
 'engineering_only':True,'training_wall_seconds':1800,'source_run_id':rid,'baseline_update_digest':phase['baseline_update_digest'],
 'acceptance_reuse':basis,'failure_recovery':ref(path),'primary_change':'Verify latest positive-update full state and complete archive bytes from the failed raw only.',
 'success_criteria':'Latest complete bytes/model/optimizer/allRNG/league/cursor/pending/unique coverage valid; two points retained. Fresh GPU verification remains separately pending.'}
registered=register_config(config,'tr13-timeout-latest-local-recovery');print(registered.relative_to(ROOT).as_posix())
