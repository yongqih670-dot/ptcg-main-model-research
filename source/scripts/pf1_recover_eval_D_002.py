"""Recover new D results and replay bytes from the exact stopped evaluation."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow
from ptcg_lab.storage_profile import ACTIVE
from pb2_remote_transport import bounded_rpc, download_archive, render
from scripts.pf1_sequence import BASE, ref, save, state

RUN = '20261119T080853Z_pf1-eval_D_002_db9bb9'
SUPPORT = BASE / 'D-002-oom-recovery-20261119'
OUTPUT = BASE / 'eval-D'


def main():
    started = time.monotonic()
    deadline = time.time() + 1800
    run = ROOT / 'runs' / RUN
    s, h = state()
    assert not s['active_run_id'] and not h['finite_executor'] and not (ROOT / 'research/autonomy/job.lock').exists()
    assert h['last_evaluation_run_id'] == RUN
    inputs = read_json(run / 'SOURCE_INPUTS.json')
    assert deadline < inputs['parameters']['deadline_unix']
    handle = read_json(run / 'remote-job.json')
    attempt = read_json(run / 'attempts.json')[0]
    assert attempt['result'] == 'failed'
    terminal = read_json(run / 'remote-terminal.json')
    assert terminal['terminal'] and terminal['properties']['InvocationID'] == handle['invocation_id']
    assert terminal['properties']['Result'] == 'oom-kill' and not terminal['properties']['ControlGroup']
    rel = OUTPUT.relative_to(ROOT).as_posix()
    staged = {row['path'][len(rel)+1:]: {k: row[k] for k in ('sha256','bytes')}
              for row in inputs['files'] if row['path'].startswith(rel+'/')}
    prefix = staged['series.jsonl']
    SUPPORT.mkdir(exist_ok=True)
    config = {**read_json(ROOT / 'configs/pb2-opponent-bc-science-012.json'), 'PF1_live_control_retry': True}
    remote_job = ACTIVE + '/jobs/' + RUN
    observation = SUPPORT / 'ORIGINAL_TERMINAL_AND_DELTA_MANIFEST.json'
    if not observation.exists():
        code = render('''import hashlib,json,os,pathlib,re,shutil,signal,subprocess,zipfile
signal.alarm(100)
job=pathlib.Path(JOB);out=job/'control'/REL_OUTPUT
assert job.resolve()==job and out.resolve()==out and out.stat().st_uid==job.stat().st_uid==os.getuid()==1005
def run(args):return subprocess.run(args,capture_output=True,text=True,timeout=12)
fields=['InvocationID','ExecMainStartTimestampMonotonic','ExecMainExitTimestampMonotonic','ExecMainExitTimestamp','ExecMainStatus','MainPID','ActiveState','Result','ControlGroup','MemoryPeak','MemoryMax','EffectiveMemoryMax','MemorySwapMax','OOMPolicy']
u=run(['systemctl','--user','show',HANDLE['unit']]+[v for k in fields for v in ('-p',k)]);assert u.returncode==0
p=dict(x.split('=',1) for x in u.stdout.splitlines() if '=' in x)
assert p['InvocationID']==HANDLE['invocation_id'] and p['ExecMainStartTimestampMonotonic']==HANDLE['start_monotonic'] and p['Result']=='oom-kill' and p['ActiveState']=='failed' and p['MainPID']=='0' and not p['ControlGroup']
active=run(['systemctl','--user','list-units','--state=running,activating,deactivating','--no-legend','--plain']);assert active.returncode==0 and not any('ptcg-' in x for x in active.stdout.splitlines())
j=run(['journalctl','--user','_SYSTEMD_INVOCATION_ID='+HANDLE['invocation_id'],'--no-pager','-n','25','-o','short-iso-precise'])
since=p['ExecMainExitTimestamp'];kernel=run(['journalctl','-k','--since',since,'--no-pager','-n','100','-o','short-iso-precise']);kernel_lines=[x for x in kernel.stdout.splitlines() if HANDLE['unit'] in x and re.search(r'oom|memory cgroup',x,re.I)]
mem={k:int(v.split()[0])*1024 for line in pathlib.Path('/proc/meminfo').read_text().splitlines() for k,v in [line.split(':',1)] if k in ('MemTotal','MemAvailable')}
journal=(out/'series.jsonl').read_bytes();assert hashlib.sha256(journal[:PREFIX['bytes']]).hexdigest()==PREFIX['sha256']
lines=journal.splitlines(keepends=True);assert len(lines)>=816 and all(line.endswith(b'\\n') for line in lines[:-1]);rows=[json.loads(line) for line in lines if line.endswith(b'\\n')];assert [r['series_id'] for r in rows]==list(range(len(rows)))
results={int(p.stem):json.loads(p.read_bytes()) for p in (out/'results').glob('*.json')};assert set(results)==set(range(len(results))) and len(rows)<=len(results)<=len(rows)+1
for sid in range(410,len(results)):
 row=results[sid];assert row['series_id']==sid and row['statuses']==['DONE','DONE'] and row['result'] in ('win','loss','draw') and not row['policy_invalid_count'] and not row['internal_random_fallback_count']
 if sid<len(rows):assert all(rows[sid][k]==v for k,v in row.items())
 for name in (f'episode-{sid:05}.json.gz',f'agent-logs-{sid:05}.json'):assert (out/name).stat().st_size>0
paths={x.relative_to(out).as_posix():x for x in out.rglob('*') if x.is_file()};assert set(STAGED)<=set(paths)
def ident(path):
 assert path.resolve()==path and path.stat().st_uid==1005
 with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
 return {'bytes':path.stat().st_size,'sha256':digest}
for name,identity in STAGED.items():
 if name!='series.jsonl':assert ident(paths[name])==identity,name
changes={name:ident(path) for name,path in paths.items() if name=='series.jsonl' or name not in STAGED}
archive=job/'PF1_D_002_ORIGINAL_RESULT_DELTA.zip';assert shutil.disk_usage(job).free-sum(x['bytes'] for x in changes.values())>=20*2**30
if not archive.exists():
 temp=archive.with_suffix('.zip.incomplete');assert not temp.exists()
 with zipfile.ZipFile(temp,'x',compression=zipfile.ZIP_STORED) as z:
  for name in sorted(changes):z.write(paths[name],name)
 with temp.open('rb') as stream:os.fsync(stream.fileno())
 os.link(temp,archive);temp.unlink()
with zipfile.ZipFile(archive) as z:
 assert set(z.namelist())==set(changes) and all(z.getinfo(name).file_size==x['bytes'] for name,x in changes.items())
print(json.dumps({'service':p,'active_project_services':[],'user_journal':j.stdout[-12000:],'kernel_matching_oom_lines':kernel_lines,'kernel_journal_exit':kernel.returncode,'available_memory_bytes':mem,'journal_rows':len(rows),'complete_BO3':len(results),'complete_BO3_new':len(results)-410,'old410_archives_exact':True,'archive':{'name':archive.name,**ident(archive)},'files':changes,'remote_progress_sha256':ident(job/'progress.json')['sha256']}))
''', JOB=remote_job, REL_OUTPUT=rel, HANDLE=handle, PREFIX=prefix, STAGED=staged)
        actual = bounded_rpc(config, code, SUPPORT, min(deadline, time.time()+160), 115)
        atomic_json(observation, {'at': utcnow(), 'source_run_id': RUN, 'failed_attempt': ref(run/'attempts.json'), **actual})
        print(json.dumps({k: actual[k] for k in ('service','journal_rows','complete_BO3','archive','available_memory_bytes','user_journal','kernel_matching_oom_lines')}), flush=True)
    actual = read_json(observation)
    identity = actual['archive']
    package = SUPPORT / identity['name']
    try:
        download_archive(config, ROOT, SUPPORT, remote_job+'/'+identity['name'], package, identity, deadline, int(deadline-time.time()-70))
        restore_original(actual, package, prefix, h['evaluation_schedule'])
    except BaseException:
        book_support(time.monotonic()-started, False)
        raise
    book_support(time.monotonic()-started, True)


def restore_original(actual, package, prefix, schedule_ref):
    from scripts.pf1_evaluation_worker import recover

    restored = SUPPORT / 'original-output-delta'
    restored.mkdir(exist_ok=True)
    with zipfile.ZipFile(package) as z:
        assert set(z.namelist()) == set(actual['files'])
        for name, identity in actual['files'].items():
            rel = PurePosixPath(name)
            assert not rel.is_absolute() and '..' not in rel.parts
            raw = z.read(name)
            assert len(raw) == identity['bytes'] and hashlib.sha256(raw).hexdigest() == identity['sha256']
            path = restored / name
            path.parent.mkdir(exist_ok=True, parents=True)
            if path.exists():assert path.read_bytes() == raw
            else:path.write_bytes(raw)
    original_journal = (restored/'series.jsonl').read_bytes()
    old_journal = OUTPUT / 'series.jsonl'
    assert hashlib.sha256(original_journal[:prefix['bytes']]).hexdigest() == prefix['sha256']
    assert original_journal.startswith(old_journal.read_bytes())
    for name, identity in actual['files'].items():
        if name == 'series.jsonl' or name.endswith('.tmp'):continue
        target = OUTPUT / name
        target.parent.mkdir(exist_ok=True, parents=True)
        if target.exists():assert sha256(target) == identity['sha256']
        else:os.link(restored/name, target)
    # Keep the exact remote bytes as evidence. Complete an interrupted append
    # only in the canonical journal, using the already committed result file.
    incoming = OUTPUT / 'series.jsonl.recovered-incoming'
    incoming.write_bytes(original_journal)
    os.replace(incoming, old_journal)
    schedule = read_json(ROOT / schedule_ref['path'])
    rows = recover(OUTPUT, schedule, 'D')
    assert len(rows) == actual['complete_BO3'] and [r['series_id'] for r in rows] == list(range(len(rows)))
    assert all(r['result'] != 'error' and r['statuses'] == ['DONE','DONE'] and not r['policy_invalid_count'] for r in rows)
    atomic_json(SUPPORT/'ORIGINAL_ARCHIVE_RECOVERED.json', {
        'at': utcnow(), 'source_run_id': RUN, 'original_complete_BO3': len(rows),
        'newly_returned_BO3_from_failed_run': len(rows)-410,
        'original_journal': ref(restored/'series.jsonl'), 'canonical_journal': ref(old_journal),
        'verified_complete_delta_archive': ref(package), 'original_410_prefix_byte_exact': True,
        'all_complete_game_results_logs_replays_preserved': True, 'errors': 0,
        'preserved_original_failed_attempt': ref(ROOT/'runs'/RUN/'attempts.json'), 'schedule': schedule_ref,
    })


def book_support(elapsed, complete):
    s, h = state()
    assert not s['active_run_id'] and not h['finite_executor']
    h['CPU_seconds_charged'] += elapsed
    s['budget_used']['cpu_job_wall_hours'] += elapsed / 3600
    h['support_costs'].append({'at':utcnow(),'kind':'D_002_same_original_raw_delta_archive_recovery','seconds':elapsed,'completed':complete,'new_raw':0,'new_science':0})
    if complete:
        receipt = SUPPORT / 'ORIGINAL_ARCHIVE_RECOVERED.json'
        n = read_json(receipt)['original_complete_BO3']
        h['evaluation_progress']['D'].update(series_returned=n, complete=n==1640, raw_count=2, last_run_id=RUN, archive_recovery=ref(receipt))
        h['D_002_oom_recovered_archive'] = ref(receipt)
        s['next_action'] = f'Continue frozen D at first missing BO3 {n}, then S3 and S4.'
    save(s)
    print(json.dumps({'complete':complete,'elapsed_seconds':elapsed,'D':h['evaluation_progress']['D']}), flush=True)


if __name__ == '__main__':
    main()
