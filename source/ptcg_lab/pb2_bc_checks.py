"""Teacher-forced numerical references; no demonstration becomes a PPO rollout."""
import copy
from pathlib import Path
import torch
from .framework_v2_training import semantic_digest
from .io import atomic_json, utcnow
from .tr17_rl_core import merged_scores, rng_state
from .tr17_sampling import cpu_replica


def teacher_reference(model, games, stop):
    before = semantic_digest(rng_state())
    replica = cpu_replica(model)
    result = copy.deepcopy(games)
    with torch.no_grad():
        for game in result:
            from .tr17_policy_extensions import complete_sequences
            if len(complete_sequences(game)) != 1:
                raise ValueError('Numerical teacher reference requires a whole actor game')
            memory = None
            for decision in game:
                if decision.get('source_role') != 'teacher_forced_current_learner_forward_only':
                    raise ValueError('Teacher reference received another data role')
                if decision['sequence_start']:
                    memory = None
                selected = 0.
                for j, step in enumerate(decision['steps']):
                    scores, values, memory = replica.forward_step(torch.from_numpy(step['rows']), memory, advance=j == 0)
                    distribution = torch.distributions.Categorical(logits=merged_scores(scores, step['mapping'], step['n'], stop).double())
                    step['old_full_logp'] = distribution.logits.cpu().numpy().copy()
                    selected += float(distribution.logits[step['target']])
                    if j == 0:
                        decision['old_value'] = float(values[0, 0])
                decision['old_logp'] = selected
                decision['reference_role'] = 'current_learner_CPU_teacher_forcing_only_not_behavior_rollout'
                if decision['terminal']:
                    memory = None
    if semantic_digest(rng_state()) != before:
        raise ValueError('Teacher reference computation consumed a learner RNG stream')
    return result


def audit_batch(model, games, stop, output, revision):
    from .pb2_gpu_checks import before_optimizer
    if next(model.parameters()).device.type != 'cuda':
        raise ValueError('Real BC numerical acceptance requires the controlled server GPU')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    references = teacher_reference(model, games, stop)
    decisions = [d for game in references for d in game]
    result = before_optimizer(model, decisions, stop, output, revision)
    result.update(at=utcnow(), input_role='current_learner_teacher_forcing',
                  public_demonstrations_not_behavior_PPO_data=True, PPO_effective_unique_credit=0,
                  complete_actor_games=len(references), optimizer_steps_during_parity=0)
    atomic_json(output / 'PB2-BC-input-parity.json', result)
    return result
