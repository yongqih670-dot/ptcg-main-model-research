"""Finite fixed-input PPO adapter over the actual A/B transaction API.

The caller must already own a controlled engineering job and fully load/audit
its frozen inputs. No loading, sampling, tickets, network, or science registry
operations occur in this module. Guard/save/ACK callbacks are mandatory.
"""
import copy
import math
import time

def run_fixed(core,transaction,model,optimizer,decisions,partial,settings,stop,*,
              expected_indices,guard,commit,verify_ack,sequence_cache=None,clock=time.monotonic):
    if not expected_indices or not all(callable(f) for f in (guard,commit,verify_ack)):
        raise ValueError('Frozen finite batch schedule and actual guard/commit/ACK callbacks required')
    if len(expected_indices)>4096:raise ValueError('Bounded engineering step count required')
    import numpy as np
    transaction.validate(partial,len(decisions),settings['epochs'],decisions=decisions)
    before=copy.deepcopy(partial);steps=[];points=[];last_commit=None;began=clock()
    for frozen in expected_indices:
        guard('before_optimizer',800,240)
        chosen=transaction.next_batch(partial,settings['epochs'],sequence_cache) if sequence_cache else transaction.next_batch(partial,settings['epochs'])
        if chosen is None or not np.array_equal(chosen,np.asarray(frozen,dtype=np.int64)):
            raise ValueError('Frozen batch order or partial cursor differs')
        metrics=core.ppo_step(model,optimizer,[decisions[i] for i in chosen],partial['advantages'][chosen],partial['returns'][chosen],stop,
            clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],
            max_grad_norm=settings['max_grad_norm'],target_kl=settings['target_kl'],normalize_advantages=False,
            critic_updates_shared_trunk=settings.get('critic_updates_shared_trunk',True),record_gradient_components=False)
        if sequence_cache:transaction.acknowledge(partial,chosen,metrics,settings['epochs'],0,sequence_cache)
        else:transaction.acknowledge(partial,chosen,metrics,settings['epochs'],0)
        guard('before_commit',800,240)
        receipt=commit(model,optimizer,partial)
        if not verify_ack(receipt):raise RuntimeError('Reliable checkpoint full hash ACK not accepted')
        now=clock()
        if last_commit is not None and now-last_commit>800:raise RuntimeError('Reliable completed-to-completed gap exceeds 800s')
        last_commit=now;points.append(receipt);steps.append({'indices':list(map(int,chosen)),'metrics':metrics})
        if metrics['skipped_for_kl'] and len(steps)!=len(expected_indices):raise RuntimeError('Frozen workload ended early under unchanged KL gate; invalid comparison')
    # Second point is required even for a one-step cut; no extra optimizer.
    if len(points)<2:
        guard('second_recovery_point',800,240);receipt=commit(model,optimizer,partial)
        if not verify_ack(receipt):raise RuntimeError('Second full ACK missing')
        if clock()-last_commit>800:raise RuntimeError('Second reliable point outside 800s')
        points.append(receipt)
    if points[-1].get('commit_id')==points[-2].get('commit_id'):raise RuntimeError('Two distinct reliable points required')
    return {'complete':True,'science_credit':0,'engineering_only':True,'steps':steps,'recovery_points':points,
            'partial_before':before,'partial_after':copy.deepcopy(partial),'wall_seconds':clock()-began,
            'native_sampling':'Separate actual controlled Engine/collect_series fixture required; no substitution by synthetic rows.'}
