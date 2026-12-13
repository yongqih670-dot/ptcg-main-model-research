import json,collections,re,os,hashlib,zlib,zipfile,time
from pathlib import Path
R=Path(r'D:/project'); O=Path(__file__).parent
fs=json.loads((O/'inventory.json').read_text())
def sums(key):
 c=collections.Counter()
 for f in fs:c[key(f)]+=f['size']
 return [(k,round(v/2**30,3)) for k,v in c.most_common(30)]
print('TOP',sums(lambda f:f['path'].split('/')[0]))
print('NAMES',sums(lambda f:Path(f['path']).name if not re.search('[0-9a-f]{32}',Path(f['path']).name) else '<hash-named>'))
cache=[f for f in fs if '__pycache__' in f['path'].split('/') or '.pytest_cache' in f['path'].split('/')]
source_cache=[f for f in cache if not f['path'].startswith(('.venv/','.venv-gpu/')) and (R/Path(f['path']).parent.parent/(Path(f['path']).name.split('.')[0]+'.py')).exists()]
print('CACHE',sum(f['size'] for f in cache)/2**30,'SOURCE_BACKED',sum(f['size'] for f in source_cache)/2**30)
(O/'rebuildable-bytecode.json').write_text(json.dumps(source_cache,indent=2))
for prefix in ['tmp/','releases/github_sync_20261028/','research/framework_optimization/','research/autonomy/backups/']:
 a=[f for f in fs if f['path'].startswith(prefix)]; print('SAMPLE',prefix,[(f['path'],round(f['size']/2**20,1)) for f in sorted(a,key=lambda f:f['size'],reverse=True)[:6]])
# Exact candidate groups by size and basename; full hashes will verify content.
groups=collections.defaultdict(list)
for f in fs:
 if f['size']>=1024*1024: groups[(f['size'],Path(f['path']).name)].append(f)
dups=[g for g in groups.values() if len(g)>1]
dups.sort(key=lambda g:g[0]['size']*(len(g)-1),reverse=True)
print('DUP_CANDIDATES',len(dups),sum(g[0]['size']*(len(g)-1) for g in dups)/2**30)
(O/'duplicate-candidates.json').write_text(json.dumps(dups,indent=2))
print('DUP_TOP', [[round(g[0]['size']/2**20,1),len(g),[f['path'] for f in g[:4]]] for g in dups[:15]])
# Group runs by their subdirectory role, disjoint counts.
print('RUN_ROLES',sums(lambda f:f['path'].split('/')[2] if f['path'].startswith('runs/') and len(f['path'].split('/'))>2 else '(not runs)'))
