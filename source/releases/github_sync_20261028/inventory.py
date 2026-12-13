"""Read-only publication inventory. Never imports or changes the live controller."""
from pathlib import Path
from collections import Counter, defaultdict
import os, json, time, shutil

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
if os.name == 'nt': ROOT = Path('\\\\?\\' + str(ROOT))
SKIP = {'.git', '.venv', '.venv-gpu', '__pycache__', 'wheels', 'tools',
        'node_modules', '.kaggle', '.ssh', 'holdout'}
started = time.time()
rows = []
errors = []
for top in ('ptcg_lab','scripts','tests','configs','agents','research','runs','data','releases'):
    for directory, dirs, files in os.walk(ROOT/top, onerror=lambda e: errors.append(str(e.filename))):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.endswith('.dist-info')]
        for name in files:
            p=Path(directory)/name
            if p.is_symlink() or p.suffix in ('.pyc','.tmp','.lock') or name.startswith('.incoming'): continue
            try: s=p.stat()
            except OSError:
                errors.append(p.relative_to(ROOT).as_posix()); continue
            rows.append({'path':p.relative_to(ROOT).as_posix(), 'bytes':s.st_size,
                         'mtime_ns':s.st_mtime_ns, 'inode':s.st_ino, 'device':s.st_dev})
groups=defaultdict(lambda:[0,0])
for r in rows:
    parts=r['path'].split('/')
    group='/'.join(parts[:3] if parts[0]=='runs' else parts[:2])
    groups[group][0]+=1;groups[group][1]+=r['bytes']
payload={'cutoff_unix':started,'active_run':json.loads((ROOT/'research/autonomy/state.json').read_text(encoding='utf-8'))['active_run_id'],
         'files':rows,'inaccessible_metadata':errors, 'protected_pool_contents_read':False}
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'inventory.local.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
summary={'file_count':len(rows),'logical_bytes':sum(r['bytes'] for r in rows),
         'inode_unique_bytes':sum({(r['device'],r['inode']):r['bytes'] for r in rows}.values()),
         'seconds':time.time()-started,'free_bytes':shutil.disk_usage(ROOT).free,
         'largest_groups':sorted(groups.items(),key=lambda v:v[1][1],reverse=True)[:45],
         'inaccessible_metadata_count':len(errors)}
(OUT/'inventory-summary.local.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
