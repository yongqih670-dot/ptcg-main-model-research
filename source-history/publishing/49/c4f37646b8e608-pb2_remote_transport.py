"""Small control messages and on-disk input transfer for finite PB2 jobs."""
from pathlib import Path
import re, shutil, subprocess, time
from ptcg_lab.io import atomic_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command


def render(source, **values):
    pattern = r'\b(?:' + '|'.join(map(re.escape, values)) + r')\b'
    result = re.sub(pattern, lambda match: repr(values[match.group()]), source)
    compile(result, '<remote-control>', 'exec')
    return result


def upload_inputs(config, run, archive, root, project, rpc):
    """Create only this immutable job directory, then transfer its input file."""
    job = root + '/jobs/' + run.name
    prepared = rpc(render('''import pathlib,json,os
root=pathlib.Path(ROOT_PATH)
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
job=root/'jobs'/RUN_ID;job.mkdir(mode=0o700)
print(json.dumps({'prepared_job':str(job)}))
''', ROOT_PATH=root, PROJECT_ID=project, RUN_ID=run.name))
    assert prepared['prepared_job'] == job
    command = ssh_command(config)
    # Reuse the validated SSH target/options; scp uses upper-case -P for its port.
    options = command[2:command.index('project_user@<PTCG_SERVER_HOST>')]
    options[options.index('-p')] = '-P'
    source = archive.relative_to(run.parents[1]).as_posix()
    started = time.monotonic()
    timeout = min(600, int(float(__import__('os').environ['PTCG_PB2_DEADLINE'])-time.time()-120))
    assert timeout > 30
    process = subprocess.run([shutil.which('scp') or 'scp', *options, source,
                              'project_user@<PTCG_SERVER_HOST>:'+job+'/inputs.zip'],
                             cwd=run.parents[1], capture_output=True, text=True, timeout=timeout)
    atomic_json(run/'INPUT_TRANSFER.json', {'at':utcnow(),'seconds':time.monotonic()-started,
                'bytes':archive.stat().st_size,'sha256':sha256(archive),
                'exit_code':process.returncode,'stderr_tail':process.stderr[-3000:]})
    if process.returncode:
        raise RuntimeError('Input file transfer failed; preserve the original job and cost')
