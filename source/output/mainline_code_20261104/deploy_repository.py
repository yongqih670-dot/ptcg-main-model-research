"""Install only the new code/ checkout. Existing jobs and environment are read-only."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
manifest = json.loads((HERE / 'DEPLOYMENT_MANIFEST.json').read_text(encoding='utf-8'))
payload = (HERE / 'code-repository.tar.gz').read_bytes()
assert hashlib.sha256(payload).hexdigest() == manifest['package_sha256']
assert len(payload) < 16 * 1024 * 1024
runtime = json.loads((HERE / 'code/provenance/TR17_SOURCE_BINDINGS.json').read_text(encoding='utf-8'))
parameters = {'manifest': manifest, 'payload_base64': base64.b64encode(payload).decode(),
    'run_id': runtime['scientific_run_id'], 'runtime_hashes': runtime['accepted_runtime_sha256']}
remote = 'P=' + repr(parameters) + '\n' + r'''
import base64,ctypes,datetime,hashlib,io,json,os,pathlib,shutil,subprocess,tarfile
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
target=root/'code'
assert P['manifest']['server_target']==str(target)
assert root.resolve()==root and not root.is_symlink() and root.stat().st_uid==os.getuid()
owner=json.loads((root/'.ptcg-owner.json').read_text())
assert owner['uid']==os.getuid() and owner['root']==str(root)
assert not target.exists() and not target.is_symlink(), 'Refuse to overwrite existing code/'
assert shutil.disk_usage(root).free>20*2**30+64*2**20
data=base64.b64decode(P['payload_base64'],validate=True)
assert hashlib.sha256(data).hexdigest()==P['manifest']['package_sha256']
libc=ctypes.CDLL(None,use_errno=True)
rename_noreplace=libc.renameat2
rename_noreplace.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
rename_noreplace.restype=ctypes.c_int
job=root/'jobs'/P['run_id']
identity=json.loads((job/'identity.json').read_text())
def service():
 unit=identity.get('unit')
 if not unit:return {'identity':identity}
 proc=subprocess.run(['systemctl','--user','show',unit,'--property=ActiveState,SubState,InvocationID'],capture_output=True,text=True,timeout=10)
 return {'returncode':proc.returncode,'properties':proc.stdout.strip()}
before=service()
def source_check():
 for rel,expected in P['runtime_hashes'].items():
  assert hashlib.sha256((job/'control'/rel).read_bytes()).hexdigest()==expected,rel
source_check()
stage=root/('.code-import-'+P['manifest']['package_sha256'][:16])
assert stage.parent.resolve()==root and not stage.exists() and not stage.is_symlink()
stage.mkdir(mode=0o700)
with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
 members=archive.getmembers()
 assert sum(m.size for m in members)<64*2**20
 seen=set()
 for member in members:
  rel=pathlib.PurePosixPath(member.name)
  assert member.isfile() and not rel.is_absolute() and '..' not in rel.parts and member.name not in seen
  seen.add(member.name)
  path=stage.joinpath(*rel.parts)
  assert stage in path.parents
  path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
  with path.open('xb') as output:output.write(archive.extractfile(member).read())
  path.chmod(0o644)
for rel,entry in P['manifest']['files'].items():
 path=stage/rel
 assert path.stat().st_size==entry['bytes']
 assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['sha256'],rel
def git(*args):
 proc=subprocess.run(['git','--no-optional-locks','-C',str(stage),*args],capture_output=True,text=True,timeout=30)
 if proc.returncode:raise RuntimeError(proc.stderr)
 return proc.stdout.strip()
assert git('rev-parse','HEAD')==P['manifest']['main_commit']
assert git('rev-parse','tr16-v107')==P['manifest']['baseline_commit']
assert not git('status','--porcelain')
git('fsck','--full')
for line in P['manifest']['branches']:
 name,expected=line.split()
 assert git('rev-parse',name)==expected
verify=subprocess.run(['/usr/bin/python3','-B',str(stage/'tools/verify_repository.py'),'--check-server-resources'],capture_output=True,text=True,timeout=30)
assert verify.returncode==0,verify.stderr
# Atomic publication refuses an existing destination, including a concurrent creator.
if rename_noreplace(-100,os.fsencode(stage),-100,os.fsencode(target),1)!=0:
 err=ctypes.get_errno();raise OSError(err,os.strerror(err))
source_check()
after=service()
result={'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'installed_and_verified',
 'target':str(target),'main_commit':P['manifest']['main_commit'],'baseline_commit':P['manifest']['baseline_commit'],
 'tracked_files_verified':len(P['manifest']['files']),'package_bytes':len(data),
 'package_sha256':P['manifest']['package_sha256'],'portable_verifier':json.loads(verify.stdout),
 'active_job':P['run_id'],'service_before':before,'service_after':after,
 'active_source_hashes_unchanged':len(P['runtime_hashes']),
 'existing_jobs_environment_and_live_control_not_written':True,
 'only_server_mutation':'new staged code repository then atomic publication at code/',
 'free_GiB_after':shutil.disk_usage(root).free/2**30}
print(json.dumps(result))
'''
command = ['ssh', '-T', '-i', r'C:/Users/project_user\.ssh\project_key', '-p', '22022',
    '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'ConnectTimeout=10', 'project_user@192.0.2.1', '/usr/bin/python3', '-B', '-']
result = subprocess.run(command, input=remote.encode(), capture_output=True, timeout=90)
if result.returncode:
    raise RuntimeError(result.stderr.decode(errors='replace')[-4000:])
receipt = json.loads(result.stdout)
(HERE / 'DEPLOYMENT_RECEIPT.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
