"""Inert prototype for an identity-bound, read-only clock RPC; no runtime edit."""


def clock_status_without_capacity(agent):
    import json
    import os
    import time
    from pathlib import Path
    from ptcg_lab.pb1_server_agent import validate_PB1_preview_scope
    from ptcg_lab.systemd_job import identity, terminal
    from ptcg_lab.pb1_live_clock import read_live_record, ClockNotReady

    ticket=agent.ticket
    validate_PB1_preview_scope(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
    if not agent.started or not agent.handle:
        raise ValueError('A clock read cannot initialize or start a job')
    job=Path(agent.job)
    if job.is_symlink() or job.resolve()!=job or ticket['job_directory']!=str(job):
        raise ValueError('Clock job binding changed')
    if hasattr(os,'getuid') and job.stat().st_uid!=os.getuid():
        raise ValueError('Clock job ownership changed')
    def observe():
        props=agent.systemd.inspect_service(ticket['unit'])
        boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        if identity(props,boot)!=agent.handle:
            raise ValueError('Clock service invocation changed')
        return {'identity':agent.handle,'host_boot_id':boot,'server_unix':time.time(),
                'service_properties':props,'terminal':terminal(props)}
    observed=observe()
    record=None
    if not observed['terminal']:
        try:
            record=read_live_record(job,ticket['run_id'],ticket['lease_epoch'])
        except ClockNotReady:
            pass
        except (FileNotFoundError,ProcessLookupError):
            observed=observe()
            if not observed['terminal'] or observed['service_properties'].get('ControlGroup'):
                raise ValueError('Vanished clock producer lacks same-invocation empty terminal proof')
    if observed['terminal']:
        if observed['service_properties'].get('ControlGroup'):
            raise ValueError('Terminal clock read requires an empty owned service')
        path=job/'active-clock-server.json'
        if path.exists():
            if path.is_symlink() or path.stat().st_size>16384:
                raise ValueError('Final clock record exceeds its original fixed bound')
            record=json.loads(path.read_text())
    if record is not None:
        if (record.get('run_id'),record.get('lease_epoch'))!=(ticket['run_id'],ticket['lease_epoch']):
            raise ValueError('Foreign clock record')
        observed['active-clock-server.json']=record
    return observed
