"""Bind the last committed update and full recovery audit before any evaluation."""
import copy,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.volume_scope import PARENT
from scripts.TR12_acceptance_steps import engineering,ref
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

def main():
    started=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT,s)
    phase=s['forward_phases']['TR12'];rid=phase['training_run_ids'][-1];source=ROOT/'runs'/rid
    aid=s['research_stage']['engineering_tasks']['TR12_TERMINAL_ARCHIVE_002']['run_ids']
    assert len(aid)==1;ar=ROOT/'runs'/aid[0]
    # All1480 files arrived and were individually hashed before the final
    # required-path check rejected references already evicted from the server.
    # Keep that failed attempt/cost intact; this independent audit rechecks it.
    assert len(read_json(ar/'file-receipts.json'))==1480
    assert 'Required verified artifact missing' in (ar/'stderr-01.log').read_text(encoding='utf-8')
    obs=read_json(sorted((source/'controller-failure-observations').glob('*.json'))[-1])
    point=obs['files']['checkpoint-commits/index.json']['data']['commits'][-1]
    assert point['cursor']['version']==15 and point['generation']==20
    proto=ROOT/'research/autonomy/TR12_EARLY_STOP_PROTOCOL.json'
    assert not proto.exists()
    original=ROOT/phase['protocol']['path'];assert sha256(original)==phase['protocol']['sha256']
    p=read_json(original)
    atomic_json(proto,{'at':utcnow(),'amendment_type':'prospective_user_training_termination_before_independent_evaluation',
        'authority':phase['training_stop_authority'],'original_protocol':phase['protocol'],
        'last_committed_endpoint':{'source_run_id':rid,'source_point':point,'actual_unique_lineage':106935},
        'endpoint_selection':'last committed update version15; no strength result inspected',
        'original_training_target_complete':False,'original_absolute_target':369941,'original_additional_target':320768,
        'pending6807_decisions_not_optimized_or_counted':True,
        'unchanged_inputs':{k:p[k] for k in ['training','primary_evaluation','secondary_evaluation','fixed_parent_spec','release_anchor','opponent_manifest','smoke']},
        'evaluation_samples':{'smoke':50,'TR11_parent':1600,'early_stop_candidate':1600,'development_panel':2400,'total':5650},
        'threshold':{'minimum_gain':0.05,'CI95_lower_bound_strictly_greater_than':0,'bootstrap_complete_BO3_replicates':20000},
        'native_engine_seed_unexposed':True,'paired_game_reproduction_not_claimed':True,
        'all_original_budgets_and_raw_counts_unchanged':True,'no_final_pool_access':True,
        'no_sample_extension_or_intermediate_checkpoint_selection':True,'no_automatic_promotion_or_submission':True})
    cfg=copy.deepcopy(read_json(ROOT/'configs/TR12/source-audit-001.json'))
    cfg.update(audit_variant='volume_early_stop_full_state',hypothesis_id='TR12_EARLY_STOP_FULL_STATE',
        source_run_id=rid,terminal_archive_run_id=ar.name,
        archive_source_run_ids=[PARENT,*phase['training_run_ids'],*phase['engineering_run_ids']],
        input_evidence={path.relative_to(ROOT).as_posix():sha256(path) for path in [
            ROOT/'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json',proto,original,
            source/'attempts.json',source/'remote-terminal.json',ar/'attempts.json',ar/'stderr-01.log',ar/'file-receipts.json']},
        primary_change='Cold restore both final recovery points and every pending BO3 without optimizer steps; audit unique first-epoch coverage and freeze the last committed model.',
        success_criteria='Both full checkpoints/RNG/league/cursor/pending and all archive ACKs verify, original volume goal remains incomplete, zero scientific updates.')
    cfg.pop('interrupted_recovery_report',None)
    cp=ROOT/'configs/TR12/early-stop-full-state.json';engineering(s,cfg,cp)
    phase['early_stop_protocol']=ref(proto)
    elapsed=time.monotonic()-started;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_PROTOCOL_AND_AUDIT_REGISTRATION','budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
    atomic_json(sp,s);print({'config':str(cp),'frozen_protocol':ref(proto),'endpoint':point['checkpoint']})
if __name__=='__main__':main()
