"""Create an explicit prospective native driver; retain the legacy driver bytes."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    if (ROOT/'ptcg_lab/tr13_train.py').exists():raise FileExistsError('One-time generator; preserve reviewed live driver.')
    text=(ROOT/'ptcg_lab/train_ppo.py').read_text(encoding='utf-8')
    def replace(old,new):
        nonlocal text
        if text.count(old)!=1:raise ValueError('Expected exactly one driver anchor: '+old[:90])
        text=text.replace(old,new)
    replace('from . import phase_timing', '''from . import phase_timing
from .framework_v2_training import NativeCheckpoints, advance_native_state
from . import ppo_transaction as transaction''')
    replace("    checkpoint_interval=config.get('checkpoint_interval_seconds',60)\n    if type(checkpoint_interval) not in (int,float) or not 0<checkpoint_interval<=600:raise ValueError('Checkpoint interval exceeds policy')",
'''    if config.get('hypothesis_id')!='TR13' or config['target_decisions']!=206935:
        raise ValueError('Prospective driver is limited to the directly authorized TR13 endpoint')
    profile=config['framework_v2_checkpoint_cadence']
    backend=NativeCheckpoints(output,lease_epoch,profile,capacity_root=project,
        retained_bytes=config.get('readonly_retained_bytes',0))
    checkpoint_interval=profile['trigger_after_seconds']
    partial=None;model_revision=0;inherited_pending=6807''')
    replace("    loaded=load_training_checkpoint(output,archive_spec,lease_epoch);saved=loaded['saved'];archive_spec=loaded['archive_spec']",'''    if (output/'recovery-v2.json').exists():
        restored,point=backend.restore()
        loaded={'saved':restored,'archive_spec':archive_spec,'digest':None,
                'recovery':{'generation':point['generation'],'framework_v2':point}}
    else:loaded=load_training_checkpoint(output,archive_spec,lease_epoch)
    saved=loaded['saved'];archive_spec=loaded['archive_spec']
    if saved:
        partial=saved.get('partial_ppo');model_revision=saved.get('model_state_revision',0)
        inherited_pending=saved.get('inherited_pending_remaining',6807)''')
    replace("    if resume['rng_after'] is not None:restore_rng(resume['rng_after'])",'''    if saved and (partial is not None or resume['next_series_id']<=saved['next_series_id']):restore_rng(saved['rng'])
    elif resume['rng_after'] is not None:restore_rng(resume['rng_after'])''')
    replace("        if stream_state is None:stream_state=(saved or {}).get('cpu_sampler_rng',torch.get_rng_state())",'''        if saved and (partial is not None or resume['next_series_id']<=saved['next_series_id']):
            stream_state=saved.get('cpu_sampler_rng',torch.get_rng_state())
        if stream_state is None:stream_state=(saved or {}).get('cpu_sampler_rng',torch.get_rng_state())''')
    replace("    def checkpoint_reserve():return max(45,save_seconds*1.5+30)",
            "    def checkpoint_reserve():return max(60,save_seconds*1.5+10)")
    replace("            candidate=advance_resume_state(output,archive_state,origin_prefix,archive_spec,\n                {'version':version,'trained_decisions':trained,'next_series_id':series_id},output.name,\n                lease_epoch,_verified=verified)",'''            checkpoint_cursor=series_id+int(inflight.exists())
            candidate=advance_native_state(backend,archive_state,origin_prefix,archive_spec,
                {'version':version,'trained_decisions':trained,'next_series_id':checkpoint_cursor},output.name,lease_epoch)''')
    replace("               'version':version,'trained_decisions':trained,'next_series_id':series_id,'updates':updates,**extra}",'''               'version':version,'trained_decisions':trained,'next_series_id':checkpoint_cursor,'updates':updates,
               'partial_ppo':partial,'model_state_revision':model_revision,
               'inherited_pending_remaining':inherited_pending,**extra}''')
    replace("        result=publish_training_checkpoint(output,value,archive_spec,lease_epoch,_verified=verified);recovery=result['recovery']",'''        recovery=backend.save(value,archive_spec,read_json(output/'league.json'),model_revision=model_revision)''')
    replace("            outbox.evict_consumed(archive_state,[entry['sha256'] for entry in league.entries[-1:]],_verified=verified)",
            "            # Retain all originals throughout TR13; no unreferenced-object eviction here.")
    replace("    if saved is None:save()",'''    save()
    def safe_point(gpu_required=True, next_operation_seconds=2):
        if backend.cadence.decision(next_operation_seconds,checkpoint_reserve())!='continue':save()
        if control:control.wait(checkpoint_reserve(),gpu_required=gpu_required)
        if backend.cadence.decision(next_operation_seconds,checkpoint_reserve())!='continue':save()''')
    replace("        if config.get('hypothesis_id')!='TR12' or config.get('continuous_parent_actual_decisions')!=49173:",
            "        if config.get('hypothesis_id')!='TR13' or config.get('continuous_parent_actual_decisions')!=106935:")
    replace("            while len(decisions)<target:","            while partial is None and len(decisions)<target:")
    replace("                if control:control.wait(checkpoint_reserve(),gpu_required=sampling_device!='cpu')",
            "                safe_point(gpu_required=sampling_device!='cpu',next_operation_seconds=10)")
    replace("control=(lambda:control.wait(checkpoint_reserve(),gpu_required=sampling_device!='cpu')) if control else None,",
            "control=lambda:safe_point(gpu_required=sampling_device!='cpu'),")
    old=text[text.index("            progress('optimizing');"):text.index('            update_seconds+=time.monotonic()-t')]
    new='''            progress('optimizing');t=time.monotonic();optimizing=True
            if partial is None:
                advantages,returns=gae(decisions,settings['gamma'],settings['gae_lambda'])
                advantages=(advantages-advantages.mean())/(advantages.std()+1e-8)
                partial=transaction.begin(decisions,advantages,returns,settings['minibatch_initial'])
            transaction.validate(partial,len(decisions),settings['epochs'])
            while not partial['finished']:
                safe_point(next_operation_seconds=30)
                if time.time()>deadline-checkpoint_reserve():
                    save();progress('partial_update_committed_at_soft_deadline');return
                chosen=transaction.next_batch(partial,settings['epochs'])
                epoch=partial['epoch'];offset=partial['offset']
                try:
                    metrics=ppo_step(model,optimizer,[decisions[i] for i in chosen],partial['advantages'][chosen],partial['returns'][chosen],features.b.STOP,
                        clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],
                        max_grad_norm=settings['max_grad_norm'],target_kl=settings['target_kl'],normalize_advantages=False,
                        critic_updates_shared_trunk=settings.get('critic_updates_shared_trunk',True),
                        record_gradient_components=bool(config.get('continuous_parent_actual_decisions') is not None and epoch==0 and offset==0))
                except torch.cuda.OutOfMemoryError:
                    optimizer.zero_grad(set_to_none=True);torch.cuda.empty_cache()
                    alternatives=[x for x in settings['minibatch_memory_fallbacks'] if x<partial['minibatch']]
                    if not alternatives:raise
                    partial['minibatch']=max(alternatives);progress('minibatch_memory_fallback',minibatch=partial['minibatch']);continue
                transaction.acknowledge(partial,chosen,metrics,settings['epochs'],inherited_pending)
                if not metrics['skipped_for_kl']:model_revision+=1
                if backend.cadence.must_checkpoint(30,checkpoint_reserve()):save()
                if torch.cuda.max_memory_allocated()/2**30>10:raise RuntimeError('VRAM policy limit exceeded')
            logs=partial['logs'];minibatch=partial['minibatch']
'''
    replace(old,new)
    replace("            row['unique_PPO_trained_decisions']=update_decisions(row)",'''            row['unique_PPO_trained_decisions']=update_decisions(row)
            row['inherited_pending_first_epoch_coverage']=partial['inherited_first_epoch_coverage']
            row['new_sampling_first_epoch_coverage']=row['unique_PPO_trained_decisions']-row['inherited_pending_first_epoch_coverage']
            row['inherited_pending_not_covered']=inherited_pending-row['inherited_pending_first_epoch_coverage']
            row['positive_optimizer_steps']=partial['positive_optimizer_steps']
            inherited_pending=0;partial=None''')
    replace("            save()\n            if consumed_for_barrier is not None:",'''            league.freeze(version)
            save()
            if consumed_for_barrier is not None and not config.get('framework_v2_checkpoint_cadence'):''')
    replace("    except ControlledTrainingStop as exc:\n        if optimizing:progress('partial_update_abandoned_for_control',control_stop_reason=str(exc))\n        else:\n            save();progress('checkpointed_for_control',control_stop_reason=str(exc),unfinished_BO3_excluded=inflight.exists())\n        return\n    finally:engine.close()",'''    except ControlledTrainingStop as exc:
        save();progress('checkpointed_for_control',partial_PPO_preserved=partial is not None,
                        control_stop_reason=str(exc),unfinished_BO3_excluded=inflight.exists())
        return
    finally:
        engine.close();backend.close()''')
    (ROOT/'ptcg_lab/tr13_train.py').write_text(text,encoding='utf-8')
    print('Created TR13 prospective driver; legacy train_ppo.py unchanged.')


if __name__=='__main__':main()
