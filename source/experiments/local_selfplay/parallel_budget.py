"""Two-host admission/accounting core. Only the primary coordinator may persist it.

This module never starts jobs, modifies the project ledger, or grants authority.
The primary runner must reserve both hosts before issuing local launch tickets.
"""
from dataclasses import dataclass, asdict
import math


def seconds(value):
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError('Invalid finite time amount')
    return value


@dataclass
class Lease:
    run_id: str
    host: str
    kind: str
    limit_seconds: float
    wall_ceiling_seconds: float
    identity: dict
    charged_seconds: float = 0.
    gross_seconds: float = 0.
    wait_seconds: float = 0.
    terminal: bool = False


class ParallelBudget:
    def __init__(self, ceilings, prior_usage, phase_prior_usage):
        self.ceilings = {k: seconds(v) for k, v in ceilings.items()}
        self.prior = {k: seconds(prior_usage[k]) for k in ('gpu', 'cpu')}
        self.phase_prior = {k: seconds(phase_prior_usage[k]) for k in ('gpu', 'cpu')}
        self.leases = {}
        self._check()

    @classmethod
    def from_project_snapshot(cls, policy, state, phase_name='TR12'):
        """Remove active attempt's already billed time before adopting it once."""
        budget = policy['budget']; phase = state['forward_phases'][phase_name]
        used = {k: seconds(state['budget_used'][k+'_job_wall_hours'])*3600 for k in ('gpu','cpu')}
        phase_used = {k: max(0.,used[k]-seconds(phase['baseline_budget_used'][k+'_job_wall_hours'])*3600)
                      for k in ('gpu','cpu')}
        active = state.get('active_job')
        billed = seconds(active.get('accounted_seconds',0)) if active else 0.
        if active:
            kind = active['compute_kind']
            if kind not in used or billed > used[kind] or billed > phase_used[kind]:
                raise ValueError('Active charge cannot be reconciled to snapshot')
            used[kind] -= billed; phase_used[kind] -= billed
        ceilings = {
            'project_gpu':(budget['gpu_job_wall_hours_max']-budget['gpu_job_wall_hours_reserved_final'])*3600,
            'project_cpu':(budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final'])*3600,
            'phase_gpu':phase['GPU_hours_max']*3600,'phase_cpu':phase['CPU_hours_max']*3600,
            'phase_combined':phase['combined_hours_max']*3600}
        result = cls(ceilings,used,phase_used)
        if active:
            remote = state.get('remote_job',{})
            if remote.get('run_id') != active['run_id'] or not remote.get('identity'):
                raise ValueError('Active server job has no matching invocation identity')
            result.reserve(active['run_id'],'server',active['compute_kind'],active['limit_seconds'],
                           active.get('wall_ceiling_seconds',active['limit_seconds']),remote['identity'])
            result.observe(active['run_id'],active.get('gross_wall_seconds',billed),billed,
                           active.get('verified_shared_wait_seconds',0))
        return result

    def totals(self, include_reserved=False):
        additional = {'gpu':0.,'cpu':0.}
        for lease in self.leases.values():
            amount = lease.limit_seconds if include_reserved and not lease.terminal else lease.charged_seconds
            additional[lease.kind] += amount
        project = {k:self.prior[k]+additional[k] for k in additional}
        phase = {k:self.phase_prior[k]+additional[k] for k in additional}
        return {'project_gpu':project['gpu'],'project_cpu':project['cpu'],
                'phase_gpu':phase['gpu'],'phase_cpu':phase['cpu'],
                'phase_combined':phase['gpu']+phase['cpu']}

    def _check(self):
        total = self.totals(include_reserved=True)
        for name, used in total.items():
            if used > self.ceilings[name]+1e-6:
                raise RuntimeError('Protected budget/reservation exceeded: '+name)

    def reserve(self,run_id,host,kind,limit_seconds,wall_ceiling_seconds,identity):
        if host not in ('local','server') or kind not in ('gpu','cpu') or not identity:
            raise ValueError('Job host, compute kind and identity are required')
        if run_id in self.leases:
            raise RuntimeError('Run identity already has a lease')
        if any(x.host==host and not x.terminal for x in self.leases.values()):
            raise RuntimeError('Host already has an unresolved job: '+host)
        limit = seconds(limit_seconds); wall = seconds(wall_ceiling_seconds)
        if not 0 < limit <= wall <= 86400:
            raise ValueError('Invalid execution limit or fixed safety window')
        lease = Lease(run_id,host,kind,limit,wall,dict(identity))
        self.leases[run_id] = lease
        try:self._check()
        except Exception:
            del self.leases[run_id]
            raise
        return asdict(lease)

    def observe(self,run_id,gross_seconds,charged_seconds,verified_wait_seconds=0.):
        """The primary existing wait verifier supplies credit; workers cannot."""
        lease = self.leases[run_id]
        gross,charged,wait = map(seconds,(gross_seconds,charged_seconds,verified_wait_seconds))
        if lease.terminal:
            raise RuntimeError('Closed attempt cannot be rewritten')
        if lease.host=='local' and wait:
            raise ValueError('Local jobs have no shared-server wait exemption')
        if abs(gross-charged-wait)>1e-5 or gross>lease.wall_ceiling_seconds+1e-6 or charged>lease.limit_seconds+1e-6:
            raise ValueError('Unverified time gap or exhausted hard limit')
        if any(new+1e-6<old for new,old in [(gross,lease.gross_seconds),(charged,lease.charged_seconds),(wait,lease.wait_seconds)]):
            raise ValueError('Progress/time cannot move backwards')
        lease.gross_seconds,lease.charged_seconds,lease.wait_seconds = gross,charged,wait
        self._check()

    def finish(self,run_id,verified_identity,terminal_verified):
        lease = self.leases[run_id]
        if verified_identity!=lease.identity or terminal_verified is not True:
            raise RuntimeError('Cannot release an unresolved or different invocation')
        if lease.terminal:raise RuntimeError('Attempt already closed')
        lease.terminal = True
        self._check()

    def snapshot(self):
        return {'ceilings_seconds':self.ceilings,'historical_project_seconds':self.prior,
                'historical_phase_seconds':self.phase_prior,
                'jobs':{k:asdict(v) for k,v in self.leases.items()},
                'charged_totals_seconds':self.totals(),
                'worst_case_with_reservations_seconds':self.totals(include_reserved=True)}
