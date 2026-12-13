import os,sys,json,hashlib,tarfile,shutil,time,platform,subprocess,traceback
from pathlib import Path
os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
os.sched_setaffinity(0,set(sorted(os.sched_getaffinity(0))[:2]))
base=Path('/kaggle/working'); source=base/'source';source.mkdir(exist_ok=True)
import importlib.metadata
print('Preinstalled kaggle-environments:',importlib.metadata.version('kaggle-environments'))
engine=base/'engine'
subprocess.run([sys.executable,'-m','pip','install','--no-deps','--disable-pip-version-check','--target',str(engine),'kaggle-environments==1.33.2'],check=True,timeout=180)
os.environ['PYTHONPATH']=str(engine)

archives=list(Path('/kaggle/input').rglob('submission.tar.gz'))
if archives:
 archive=archives[0];inp=archive.parent
else:
 import gzip
 print('Input files:',[str(p) for p in Path('/kaggle/input').rglob('*') if p.is_file()][:120])
 manifest_path=next(Path('/kaggle/input').rglob('package-manifest.json'))
 pkg=manifest_path.parent;manifest=json.loads(manifest_path.read_text())
 archive=base/'submission.tar.gz'
 with archive.open('wb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz,tarfile.open(fileobj=gz,mode='w') as tf:
  for name in sorted(list(manifest['files'])+['package-manifest.json']):
   p=pkg/name
   if name in manifest['files']:assert hashlib.sha256(p.read_bytes()).hexdigest()==manifest['files'][name]
   info=tf.gettarinfo(str(p),arcname=name);info.mtime=0;info.uid=info.gid=0;info.uname=info.gname='';info.mode=0o644
   with p.open('rb') as f:tf.addfile(info,f)
 inp=next(Path('/kaggle/input').rglob('package_probe.py')).parent
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='65184671b4b9d544e226731e42a7a78e98f14e6a37892b430a99f52db2643d7c'
with tarfile.open(archive) as tf:
 for m in tf.getmembers():
  assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
 tf.extractall(source)
for n in ['package_probe.py','evaluate.py']:shutil.copy2(inp/n,source/'ptcg_lab'/n)
sys.path.insert(0,str(source));os.chdir(source)
spec=json.loads((source/'agent-spec.json').read_text())
out=base/'tr16-linux-probe';out.mkdir(exist_ok=True)
config={'candidate':spec,'reference':spec,'series_count':4,'policy_seed':2026103100,'archive_path':str(archive),'archive_sha256':'65184671b4b9d544e226731e42a7a78e98f14e6a37892b430a99f52db2643d7c'}
(base/'probe-config.json').write_text(json.dumps(config))
os.environ.update(PTCG_JOB_RUN_ID=out.name,PTCG_JOB_DEADLINE_UNIX=str(time.time()+1500))
try:
 runner=base/'run_probe.py'
 runner.write_text("import sys,traceback,json\nfrom pathlib import Path\nsys.path.insert(0,"+repr(str(source))+")\nfrom ptcg_lab.agents import ProtocolAgent\noriginal=ProtocolAgent.__call__\ndef traced(self,*args,**kwargs):\n try:return original(self,*args,**kwargs)\n except Exception:\n  Path('/kaggle/working/action-error.txt').write_text(traceback.format_exc());traceback.print_exc();raise\nProtocolAgent.__call__=traced\nfrom ptcg_lab.package_probe import run\nrun(json.loads(Path(sys.argv[1]).read_text()),sys.argv[2])\n")
 with (base/'probe-stderr.log').open('w') as err:
  subprocess.run([sys.executable,'-B',str(runner),str(base/'probe-config.json'),str(out)],check=True,timeout=1500,stderr=err)
 m=json.loads((out/'metrics.json').read_text());assert m['complete'] and m['linux_execution_observed'] and m['cpu_only_observed'] and m['all_observed_actions_match_source']
 assert m['peak_rss_bytes']<12*1024**3 and m['max_cumulative_round_seconds']<300
 (base/'ACCEPTED.json').write_text(json.dumps({'accepted':True,'platform':platform.platform(),'cpu_affinity':sorted(os.sched_getaffinity(0)),'metrics':m},indent=2))
 print(json.dumps(m))
except Exception:
 (base/'FAILURE.txt').write_text(traceback.format_exc());raise
