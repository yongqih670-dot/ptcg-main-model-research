"""Build the isolated opt-in driver from the retained current native driver."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]
text=(root/'ptcg_lab/tr16_train.py').read_text(encoding='utf-8')
text=text.replace('TR16','TR17').replace('tr16_framework','tr17_framework').replace('1007152','939120')
for old,new in [('from .rl_core import','from .tr17_rl_core import'),('from .rl_collector import','from .tr17_collector import'),
 ('from .tr15_selfplay import SelfPlayLeague','from .tr17_selfplay import TR17League'),
 ('from .rl_sampling import','from .tr17_sampling import'),('from . import ppo_transaction as transaction','from . import tr17_transaction as transaction'),
 ('from .archive_outbox import ArchiveOutbox','from .tr17_outbox import TR17Outbox as ArchiveOutbox')]:
 text=text.replace(old,new)
text=text.replace("engineering_step=config.get('_engineering_step')","engineering_step=config.get('TR17_engineering_case')")
text=text.replace("('collect','cut','finish','probe','restore_cut')","('collect','cut','finish','probe','zero','restore_cut')")
text=text.replace("device_guard=(lambda:control.wait(90)) if control else None)","device_guard=(lambda:control.wait(90)) if control else None,reset_value=False,model_extensions=config.get('model_extensions'))")
text=text.replace("outbox=ArchiveOutbox(output,output.name,lease_epoch,optimizations=switches)","outbox=ArchiveOutbox(output,output.name,lease_epoch,optimizations=switches)")
text=text.replace("checkpoint_interval=profile['trigger_after_seconds']","checkpoint_interval=profile['trigger_after_seconds']\n    if outbox:outbox.verified=backend.objects.evidence")
needle="        model.load_state_dict(saved['model']);optimizer.load_state_dict(saved['optimizer']);restore_rng(saved['rng'])"
text=text.replace(needle,needle+'''
        if saved.get('GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start'):
            if not config.get('TR17_initial_CPU_fork') or saved['unique_PPO_trained_decisions']!=839120 or saved.get('partial_ppo'):
                raise ValueError('Only initial CPU fork may initialize new CUDA streams')
            torch.cuda.manual_seed_all(2026110400)
            saved['rng']=rng_state()
            saved['GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start']=False
            atomic_json(output/'TR17-new-GPU-stream-origin.json',{'at':utcnow(),'seed':2026110400,
                'parent_original_RNG_preserved_in_archive':True,'independent_fork_not_bit_exact_parent_continuation':True})
''')
text=text.replace("'all_rng_and_CPU_sampler_exact':True,","'all_rng_and_CPU_sampler_exact':True,")
text=text.replace("        if not config.get('staged_v2_bootstrap'):outbox.queue_recovery(recovery)","        pass # First native save below publishes the authoritative complete graph.")
text=text.replace('    def save():','    def save(publish=True):')
text=text.replace("        extra={'cpu_sampler_rng':cpu_stream.state()} if cpu_stream is not None else {}",'''        extra={k:saved[k] for k in ('TR17_arm','decision_namespace','model_extensions','fork_pending_excluded',
            'fork_parent_proof','fork_parent_model_object','fork_parent_rng_semantic_sha256','new_sampling_seed','model_schema') if k in saved}
        extra['GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start']=False
        if cpu_stream is not None:extra['cpu_sampler_rng']=cpu_stream.state()''')
old='''        if outbox:
            outbox.queue_recovery(recovery)
            # Retain all originals throughout TR17; no unreferenced-object eviction here.
        last_cp=time.monotonic();save_seconds=last_cp-began;unstaged_bytes=0'''
new='''        last_cp=time.monotonic();save_seconds=last_cp-began;unstaged_bytes=0
        if outbox and publish:
            outbox.queue_recovery(recovery,keepalive=archive_keepalive)
        return recovery'''
assert old in text;text=text.replace(old,new)
marker="    save()\n    if engineering_step=='restore_cut':"
replacement='''    def archive_keepalive(next_seconds):
        if backend.cadence.decision(next_seconds,checkpoint_reserve())=='operation_exceeds_safe_window':
            raise ValueError('One archive object cannot fit reliable checkpoint window')
        if backend.cadence.must_checkpoint(next_seconds,checkpoint_reserve()):return save(publish=False)
        return None
    save();ensure_two_points(backend,save)
    if config.get('TR17_initial_CPU_fork'):
        # Immutable zero-update GPU origin, preserved before disposable native PPO.
        atomic_json(output/'TR17-frozen-start-index.json',read_json(output/'recovery-v2.json'))
        atomic_json(output/'TR17-frozen-start.json',{'at':utcnow(),'arm':config['TR17_arm'],
            'source_run_id':output.name,'source_index_path':'TR17-frozen-start-index.json',
            'index_sha256':sha256(output/'TR17-frozen-start-index.json'),
            'point':read_json(output/'TR17-frozen-start-index.json')['points'][-1],
            'unique_PPO_trained_decisions':unique_trained,'optimizer_steps_executed':0,'native_samples':0})
    def engineering_done(stage):
        ensure_two_points(backend,save)
        atomic_json(output/'metrics.json',{'at':utcnow(),'complete':True,'engineering_only':True,
            'engineering_stage':stage,'scientific_decision_credit':0,'training_only':False,
            'unique_PPO_trained_decisions':unique_trained,'new_unique_PPO_trained_decisions':0,
            'disposable_engineering_unique':unique_trained-config['segment_start_actual_unique'],
            'partial_PPO_preserved':partial is not None,'model_revision':model_revision,'promotion_eligible':False})
        atomic_json(output/'training-updates.json',updates)
        progress(stage)
    if engineering_step=='zero':
        engineering_done('engineering_zero_fork_committed');backend.close();return
    if engineering_step=='restore_cut':'''
assert marker in text;text=text.replace(marker,replacement)
text=text.replace("partial is None or version!=41 or partial['positive_optimizer_steps']!=1","partial is None or partial['positive_optimizer_steps']<1")
text=text.replace("config.get('TR17_engineering_recovery')","not config.get('TR17_initial_CPU_fork')") # double negative in guard adjusted below
text=text.replace("if not not config.get('TR17_initial_CPU_fork')", "if config.get('TR17_initial_CPU_fork')")
text=text.replace("progress('engineering_partial_restore_committed')","engineering_done('engineering_partial_restore_committed')")
# Old phase-specific acceptance paths never run in TR17.
start=text.index("    if config.get('volume_parent_acceptance_only'):")
end=text.index('    optimizing=False',start)
text=text[:start]+text[end:]
text=text.replace("                if assignment.get('opponent_snapshot_sha256')!=league.entries[-1]['sha256'] or sha256(league.member_path(league.entries[-1]))!=assignment['opponent_snapshot_sha256']:","                selected_entry=next(e for e in league.entries if e['id']==assignment['opponent_id'])\n                if sha256(league.member_path(selected_entry))!=assignment['opponent_snapshot_sha256']:")
text=text.replace("                batch=[d for trajectory in trajectories for d in trajectory['decisions']]", "                batch=[d for trajectory in trajectories for d in trajectory['decisions']]\n                for d in batch:d['decision_namespace']=saved['decision_namespace']\n                if any(d['decision_namespace']!=saved['decision_namespace'] for d in decisions):raise ValueError('Mixed arm namespace')")
text=text.replace("save();save();progress('engineering_probe_complete');return","save();save();engineering_done('engineering_probe_complete');return")
text=text.replace("save();progress('engineering_collection_complete');return","save();engineering_done('engineering_collection_complete');return")
text=text.replace("transaction.validate(partial,len(decisions),settings['epochs'])","transaction.validate(partial,len(decisions),settings['epochs'],decisions=decisions)")
text=text.replace("                partial=transaction.begin(decisions,advantages,returns,settings['minibatch_initial'])",'''                if getattr(model,'recurrent',False):
                    from .tr17_rl_core import audit_recurrent_rollout
                    atomic_json(output/f'TR17-recurrent-replay-v{version}.json',audit_recurrent_rollout(model,decisions,features.b.STOP))
                partial=transaction.begin(decisions,advantages,returns,settings['minibatch_initial'])''')
text=text.replace("save();progress('engineering_partial_stop_committed');return", "save();engineering_done('engineering_partial_stop_committed');return")
text=text.replace("            inherited_pending=0;partial=None", "            if partial['positive_optimizer_steps']==0:raise ValueError('Zero-positive PPO cannot create a new opponent history version')\n            inherited_pending=0;partial=None")
text=text.replace("            if engineering_step=='finish':return", "            if engineering_step=='finish':engineering_done('engineering_update_finish_committed');return")
text=text.replace("        metrics={'complete':True", "        save();save()\n        metrics={'new_unique_PPO_trained_decisions':unique_trained-config['segment_start_actual_unique'],'complete':True")
text=text.replace("        save();progress('checkpointed_for_control',partial_PPO_preserved=partial is not None,", "        save();progress('checkpointed_for_control',partial_PPO_preserved=partial is not None,")
# Persist incomplete progress for clean finite segment returns as well.
text=text.replace('''        engine.close();backend.close()''','''        if not (output/'metrics.json').exists():
            atomic_json(output/'metrics.json',{'at':utcnow(),'complete':False,'training_only':True,
                'engineering_only':bool(engineering_step),'unique_PPO_trained_decisions':unique_trained,
                'new_unique_PPO_trained_decisions':0 if engineering_step else unique_trained-config['segment_start_actual_unique'],
                'scientific_decision_credit':0 if engineering_step else unique_trained-config['segment_start_actual_unique'],
                'partial_PPO_preserved':partial is not None,'promotion_eligible':False})
        engine.close();backend.close()''')
text=text.replace("    if control:control.progress=progress", "    if control:control.progress=progress\n    if getattr(model,'recurrent',False):model._checkpoint_safe_point=lambda:safe_point(next_operation_seconds=10)")
(root/'ptcg_lab/tr17_train.py').write_text(text,encoding='utf-8')
# Cold process constructs the exact extended policy, preserving value and Adam.
cold=(root/'ptcg_lab/tr16_cold_recovery.py').read_text(encoding='utf-8').replace('tr16_','tr17_').replace('from .rl_core import','from .tr17_rl_core import')
cold=cold.replace("config['parent_model_sha256'],'cuda')","config['parent_model_sha256'],'cuda',reset_value=False,model_extensions=config.get('model_extensions'))")
cold=cold.replace("    reuse=config.get('acceptance_reuse')","    reuse=None")
(root/'ptcg_lab/tr17_cold_recovery.py').write_text(cold,encoding='utf-8')
print('Built isolated TR17 native driver and current-schema cold restore')
