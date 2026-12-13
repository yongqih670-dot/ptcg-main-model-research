"""A local wrapper exiting does not prove its independent server job stopped."""
from pathlib import Path
from .io import read_json,sha256
from .systemd_job import identity,terminal


def validate_no_unreconciled_remote(root,state):
    lease=state.get('remote_job')
    if not lease:return
    relative=lease.get('terminal_receipt_path');digest=lease.get('terminal_receipt_sha256')
    if not relative or not digest:raise RuntimeError('Unreconciled remote job; verify its service before starting computation')
    root=Path(root).resolve();path=(root/relative).resolve()
    if root not in path.parents or sha256(path)!=digest:raise RuntimeError('Remote terminal receipt changed')
    receipt=read_json(path)
    for key in ['run_id','attempt','lease_epoch','host','unit']:
        if receipt.get(key)!=lease.get(key):raise RuntimeError('Remote terminal receipt identity differs')
    handle=lease.get('identity');properties=receipt.get('service_properties',{})
    if not handle or receipt.get('host_boot_id')!=handle.get('host_boot_id'):
        raise RuntimeError('Remote job termination identity is not established')
    if properties.get('LoadState')=='not-found':
        # Before the deadline, a still-running bootstrap might create the unit.
        if receipt.get('server_unix',0)<lease['deadline_unix']+60:
            raise RuntimeError('Missing service before deadline does not prove termination')
    elif identity(properties,receipt['host_boot_id'])!=handle or not terminal(properties):
        raise RuntimeError('Same remote invocation has not terminated')
