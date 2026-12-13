"""Bounded byte-exact SSH archive return using the approved project identity."""
from pathlib import Path
import hashlib
import json
import subprocess
import time

from ptcg_lab.io import atomic_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command


class LocalSSHAccessDenied(RuntimeError):
    """The whole local launcher needs an approved SSH execution context."""


def fatal_ssh_kind(detail):
    text = detail.lower()
    if 'permission denied (publickey' in text or 'permission denied, please try again' in text:
        return 'server_authentication'
    if 'host key verification failed' in text or 'remote host identification has changed' in text:
        return 'host_identity'
    if 'unprotected private key' in text or 'bad permissions' in text:
        return 'local_key_permissions'
    if ('permission denied' in text or 'access is denied' in text or '拒绝访问' in text) and any(
            value in text for value in ('identity file', 'load key', 'connect to host', 'project_key')):
        return 'local_permissions'
    if 'load key' in text and 'invalid format' in text:
        return 'local_key_format'
    return None


def approved_ssh_command(config):
    try:
        command = ssh_command(config)
    except (PermissionError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc) != 'Expected SSH identity unavailable':
            raise
        raise LocalSSHAccessDenied('Local SSH identity is blocked or unavailable. Start the whole finite controller through its approved execution context; do not retry as a network outage.') from exc
    position = command.index('project_user@192.0.2.1')
    return command[:position] + ['-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
        '-o', 'ProxyCommand=none', '-o', 'ProxyJump=none'] + command[position:]


def return_reserve_seconds(total_series, bytes_per_series, measured_bytes_per_second,
                           observed_complete_archive_bytes=0, minimum=600):
    """A return package contains cumulative results, including inherited rows."""
    import math
    assert total_series > 0 and bytes_per_series > 0 and measured_bytes_per_second > 0
    payload = max(total_series*bytes_per_series, observed_complete_archive_bytes)
    return max(minimum, math.ceil(1.3*payload/measured_bytes_per_second)+180)


def _prefix_hash(path, size):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        while size:
            block = f.read(min(size, 1024*1024))
            assert block
            h.update(block)
            size -= len(block)
    return h.hexdigest()


def resume_archive(config, root, run, remote, package, expected, deadline, seconds_max, *, attempts_max=None):
    root, run, package = Path(root), Path(run), Path(package)
    assert package.resolve().is_relative_to(root.resolve())
    assert str(remote).startswith('/srv/storage4/project_user/ptcg-hybrid-v3/jobs/')
    started = time.monotonic()
    end = min(deadline-60, time.time()+seconds_max)
    history = []
    while True:
        before = package.stat().st_size if package.exists() else 0
        assert before <= expected['bytes']
        if before == expected['bytes']:
            assert sha256(package) == expected['sha256']
            receipt = {'at': utcnow(), 'seconds': time.monotonic()-started, 'exit_code': 0,
                'bytes': before, 'sha256': expected['sha256'], 'attempts': history,
                'original_immutable_archive': remote, 'transport': 'binary_SSH_stdout_to_file',
                'rate_cap_bytes_per_second': 4*2**20, 'direct_only': True,
                'old_byte_prefix_retained': True, 'new_BO3': 0}
            atomic_json(run/'RESUMED_TRANSFER.json', receipt)
            return receipt
        if time.time() >= end-30:
            raise TimeoutError('Bounded return window ended; original verified byte prefix retained')
        if attempts_max is not None and len(history) >= attempts_max:
            raise TimeoutError('Archive connection limit reached; original byte prefix retained')
        params = {'path': str(remote), 'offset': before, 'prefix_sha256': _prefix_hash(package, before) if before else hashlib.sha256(b'').hexdigest(),
            'bytes': expected['bytes'], 'sha256': expected['sha256'], 'seconds': min(1800, max(1, int(end-time.time()-15)))}
        source = r'''import pathlib,hashlib,sys,os,time,signal
p=PARAMETERS;signal.alarm(p['seconds'])
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');path=pathlib.Path(p['path'])
assert path.resolve()==path and path.is_relative_to(root/'jobs') and path.stat().st_uid==os.getuid()==1005
assert path.stat().st_size==p['bytes']
full=hashlib.sha256();prefix=hashlib.sha256();n=0
with path.open('rb') as f:
 for block in iter(lambda:f.read(4*1024*1024),b''):
  full.update(block)
  if n<p['offset']:prefix.update(block[:p['offset']-n])
  n+=len(block)
assert full.hexdigest()==p['sha256'] and prefix.hexdigest()==p['prefix_sha256']
began=time.monotonic();sent=0
with path.open('rb') as f:
 f.seek(p['offset'])
 while block:=f.read(256*1024):
  sys.stdout.buffer.write(block);sys.stdout.buffer.flush();sent+=len(block)
  delay=sent/(4*1024*1024)-(time.monotonic()-began)
  if delay>0:time.sleep(min(delay,1))
'''.replace('PARAMETERS', repr(params))
        index = len(history)+1
        began = time.monotonic()
        error_path = run/f'ssh-archive-{index:03}.stderr.log'
        timed_out = False
        command = approved_ssh_command(config)
        with package.open('ab') as out, error_path.open('wb') as error:
            child = subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=out, stderr=error)
            try:
                child.stdin.write(source.encode('utf-8'))
                child.stdin.close()
                while child.poll() is None:
                    received = package.stat().st_size
                    assert received <= expected['bytes']
                    atomic_json(run/'TRANSFER_PROGRESS.json', {'at': utcnow(), 'received_bytes': received,
                        'target_bytes': expected['bytes'], 'resumed_original_prefix_bytes': before,
                        'attempt': index, 'elapsed_seconds': time.monotonic()-started, 'new_BO3': 0})
                    if time.time() >= end-15:
                        timed_out = True
                        break
                    time.sleep(2)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=10)
                out.flush()
        after = package.stat().st_size
        history.append({'attempt': index, 'seconds': time.monotonic()-began, 'exit_code': child.returncode,
                        'before_bytes': before, 'after_bytes': after, 'timed_out': timed_out})
        atomic_json(run/'ARCHIVE_TRANSFER_ATTEMPTS.json', history)
        if child.returncode == 0 and after == expected['bytes']:
            continue
        detail = error_path.read_text(encoding='utf-8', errors='replace')
        fatal = fatal_ssh_kind(detail)
        if fatal:
            raise LocalSSHAccessDenied('SSH return stopped without retry: '+fatal+'. Use the approved finite launcher; all bytes and fees retained.')
        if timed_out or time.time() >= end-30:
            raise TimeoutError('Return timed out; source computation remains complete and byte prefix is resumable')
        if after <= before and child.returncode != 255:
            raise RuntimeError('Archive source/read failure; original source and byte prefix retained')
        delay = (15, 30)[min(index - 1, 1)] if attempts_max is not None else 15
        if attempts_max is None or index < attempts_max:
            time.sleep(min(delay, max(0, end-time.time()-30)))
