import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
repo = HERE / 'code'
resources = json.loads((repo / 'resources/EXTERNAL_RESOURCES.json').read_text(encoding='utf-8'))
a = json.loads((repo / 'provenance/TR16_SOURCE_BINDINGS.json').read_text(encoding='utf-8'))
b = json.loads((repo / 'provenance/TR17_SOURCE_BINDINGS.json').read_text(encoding='utf-8'))
parameters = {'root': resources['server_root'], 'jobs': list(resources['required_jobs']),
    'source_checks': {a['source_run_id']: a['deployed_module_sha256'],
                      b['scientific_run_id']: b['accepted_runtime_sha256']}}
script = 'P=' + repr(parameters) + '\n' + r'''
import pathlib,json,hashlib,shutil,os,datetime
root=pathlib.Path(P['root'])
results={'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root':str(root),
 'uid':os.getuid(),'owner_uid':root.stat().st_uid,'root_symlink':root.is_symlink(),
 'code_exists':(root/'code').exists(),'free_GiB':shutil.disk_usage(root).free/2**30,
 'job_exists':{rid:(root/'jobs'/rid).is_dir() for rid in P['jobs']},'source_checks':{}}
for rid,files in P['source_checks'].items():
 failures=[]
 for rel,expected in files.items():
  path=root/'jobs'/rid/'control'/rel
  if not path.is_file(): failures.append({'path':rel,'error':'missing'})
  elif hashlib.sha256(path.read_bytes()).hexdigest()!=expected:failures.append({'path':rel,'error':'hash_differs'})
 results['source_checks'][rid]={'count':len(files),'failures':failures}
print(json.dumps(results))
'''
command = ['ssh', '-T', '-i', r'C:/Users/project_user\.ssh\project_key', '-p', '22022',
    '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'ConnectTimeout=10', 'project_user@192.0.2.1', '/usr/bin/python3', '-B', '-']
result = subprocess.run(command, input=script.encode(), capture_output=True, timeout=45)
if result.returncode:
    raise RuntimeError(result.stderr.decode(errors='replace')[:2000])
data = json.loads(result.stdout)
(HERE / 'SERVER_PRECHECK.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
print(json.dumps(data))
