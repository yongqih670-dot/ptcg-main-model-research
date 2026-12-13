"""Read the exact active TR17 service's live clock without altering its ledger."""
import json, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.server_boundary_audit import ssh_command

run = root / 'runs' / sys.argv[1]
config = read_json(run / 'config.json')
lease = read_json(run / 'remote-job.json')
if config.get('forward_phase') != 'TR17' or lease['run_id'] != run.name:
    raise ValueError('Exact registered TR17 run required')
script = '''import hashlib,json,os,sys,time
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Exact owned job required')
t=json.loads((p/'ticket.json').read_bytes())
h=json.loads((p/'source-hashes.json').read_bytes())
for name in ['ptcg_lab/tr17_live_clock.py','ptcg_lab/io.py']:
 if hashlib.sha256((p/'control'/name).read_bytes()).hexdigest()!=h[name]:raise ValueError('Checker source differs')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
from ptcg_lab.tr17_live_clock import read_live_record
props=systemd_job.inspect_service(t['unit'])
if systemd_job.terminal(props):raise ValueError('Live observation requires active service')
row=read_live_record(p,t['run_id'],t['lease_epoch'])
out={'service_properties':props,'live_record':row,
 'live_age_seconds':time.monotonic()-row['observed_monotonic'],
 'durable_record':json.loads((p/'active-clock-server.json').read_bytes())}
for name in ['actual-resource-share.json','gpu-start-probe.json','interruption-staging.json']:
 if (p/name).exists():out[name]=json.loads((p/name).read_bytes())
print(json.dumps(out))
'''.replace('RUN', repr(run.name))
result = subprocess.run(ssh_command(config) + ['python3 -'], input=script,
    capture_output=True, text=True, encoding='utf-8', timeout=30)
if result.returncode:
    raise RuntimeError(result.stderr[:2000])
row = {'at': utcnow(), 'run_id': run.name, 'observation': json.loads(result.stdout)}
folder = run / 'diagnostics'
folder.mkdir(exist_ok=True)
target = folder / ('live-clock-' + row['at'].replace(':', '').replace('+', '_') + '.json')
atomic_json(target, row)
print(json.dumps({'evidence': str(target.relative_to(root)), **row}, ensure_ascii=False, indent=2))
