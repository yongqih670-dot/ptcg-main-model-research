"""Supervised joint action NLL through the inherited complete-game GRU path."""


def supervised_step(model, optimizer, games, stop, *, max_grad_norm=.5, game_forward=None):
    import torch
    from .tr17_rl_core import evaluate_sequences
    if not getattr(model, 'recurrent', False):
        raise ValueError('PB2 BC must preserve the inherited recurrent model')
    if next(model.parameters()).device.type != 'cuda':
        raise ValueError('Scientific supervised updates require the controlled server GPU')
    if model.training:
        raise ValueError('Preserve inherited eval-mode forward equations during BC')
    if getattr(model, '_frozen_tables', None) is not None:
        raise ValueError('Learner has stale frozen table cache')
    n = sum(len(game) for game in games)
    if not n or any(not game for game in games):
        raise ValueError('Empty supervised complete-game batch')
    if any(d.get('source_role') != 'teacher_forced_current_learner_forward_only' for game in games for d in game):
        raise ValueError('Supervised teacher input role differs')
    revisions = {d['policy_version'] for game in games for d in game}
    if len(revisions) != 1:
        raise ValueError('Teacher-forced batch must use one current learner revision')
    optimizer.zero_grad(set_to_none=True)
    nll = 0.
    # Backpropagate each whole game before releasing its graph. Accumulation
    # yields the batch mean over joint decisions without truncating BPTT.
    for game in games:
        if game_forward is None:
            logp = evaluate_sequences(model, game, stop)[0]
        else:
            _, logp, _ = game_forward(model, game, stop)
        loss = -logp.sum() / n
        if not torch.isfinite(loss):
            raise ValueError('Nonfinite teacher joint action NLL')
        nll += float(loss.detach())
        loss.backward()
    parameters = [p for p in model.parameters() if p.requires_grad]
    norm = torch.nn.utils.clip_grad_norm_(parameters, max_grad_norm, error_if_nonfinite=True)
    if not any(p.grad is not None and torch.count_nonzero(p.grad) for p in parameters):
        raise ValueError('No genuine supervised parameter gradient')
    from .tr17_rl_core import UNUSED
    from .tr17_policy_extensions import value_parameter
    if any(p.grad is not None for name, p in model.named_parameters()
           if name.removeprefix('base.').startswith(UNUSED) or value_parameter(name)):
        raise ValueError('An unused/hidden branch or value-only head received a teacher gradient')
    optimizer.step()
    return {'joint_action_NLL': nll, 'nonforced_decisions': n, 'complete_actor_games': len(games), 'gradient_norm_before_clip': float(norm), 'one_genuine_optimizer_step': True, 'reward_or_hidden_targets_used': False, 'PPO_effective_unique_credit': 0}


def teacher_metrics(model, games, stop, *, safe_point=None, game_forward=None):
    """Descriptive teacher forcing; no optimizer and no simulated win-rate claim."""
    from collections import Counter, defaultdict
    import torch
    from .tr17_policy_extensions import complete_sequences
    from .tr17_rl_core import merged_scores
    counts, per_context = Counter(), defaultdict(Counter)
    if model.training:
        raise ValueError('Validation must preserve inherited eval-mode equations')
    with torch.no_grad():
        for game in games:
            if len(complete_sequences(game)) != 1:
                raise ValueError('Teacher metrics require complete actor games')
            packed = iter(game_forward(model, game, stop, safe_point=safe_point)[0]) if game_forward else None
            memory = None
            for decision in game:
                if safe_point and packed is None:
                    safe_point()
                if decision.get('source_role') != 'teacher_forced_current_learner_forward_only':
                    raise ValueError('Metrics received another actor input role')
                if decision['sequence_start']:
                    memory = None
                context = str(decision['context'])
                correct, nll = True, 0.
                for j, step in enumerate(decision['steps']):
                    if packed is None:
                        rows = torch.from_numpy(step['rows']).to(next(model.parameters()).device)
                        scores, _, memory = model.forward_step(rows, memory, advance=j == 0)
                        logits = merged_scores(scores, step['mapping'], step['n'], stop).double()
                        logp = torch.log_softmax(logits, dim=0)
                    else:
                        logp = next(packed)
                    value = float(logp[step['target']])
                    if not torch.isfinite(logp[step['target']]):
                        raise ValueError('Nonfinite current-learner teacher target likelihood')
                    nll -= value
                    hit = int(int(logp.argmax()) == step['target'])
                    correct = correct and bool(hit)
                    counts['conditional_correct'] += hit
                    counts['conditional_steps'] += 1
                    counts['teacher_STOP_steps'] += int(step['target'] == step['n'])
                for counter in (counts, per_context[context]):
                    counter['nonforced_decisions'] += 1
                    counter['joint_action_correct'] += int(correct)
                    counter['joint_NLL_sum'] += nll
                if decision['terminal']:
                    memory = None
            counts['complete_actor_games'] += 1
    if not counts['nonforced_decisions']:
        raise ValueError('Empty teacher validation cohort')
    return {'counts': dict(counts), 'joint_action_NLL_per_nonforced_decision': counts['joint_NLL_sum']/counts['nonforced_decisions'],
            'joint_action_class_accuracy': counts['joint_action_correct']/counts['nonforced_decisions'],
            'conditional_class_accuracy': counts['conditional_correct']/counts['conditional_steps'],
            'per_context': {key: dict(value) for key, value in per_context.items()},
            'teacher_forcing_only_not_strength_evidence': True, 'optimizer_steps': 0}
