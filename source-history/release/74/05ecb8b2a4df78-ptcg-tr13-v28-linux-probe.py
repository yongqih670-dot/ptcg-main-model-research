import os,sys,json,hashlib,tarfile,shutil,time,platform,subprocess,traceback
from pathlib import Path
os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
os.sched_setaffinity(0,set(sorted(os.sched_getaffinity(0))[:2]))
base=Path('/kaggle/working'); source=base/'source';source.mkdir(exist_ok=True)
inp=next(Path('/kaggle/input').rglob('submission.tar.gz')).parent
archive=inp/'submission.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='20752e097d54be4dabef77576f21395065b7c598d0f12eade04c0ce668a2b2c7'
with tarfile.open(archive) as tf:
 for m in tf.getmembers():
  assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
 tf.extractall(source)
for n in ['package_probe.py','evaluate.py']:shutil.copy2(inp/n,source/'ptcg_lab'/n)
sys.path.insert(0,str(source));os.chdir(source)
spec=json.loads((source/'agent-spec.json').read_text())
out=base/'tr13-linux-probe';out.mkdir(exist_ok=True)
config={'candidate':spec,'reference':spec,'series_count':4,'policy_seed':2026103100,'archive_path':str(archive),'archive_sha256':'20752e097d54be4dabef77576f21395065b7c598d0f12eade04c0ce668a2b2c7'}
(base/'probe-config.json').write_text(json.dumps(config))
os.environ.update(PTCG_JOB_RUN_ID=out.name,PTCG_JOB_DEADLINE_UNIX=str(time.time()+1500))
try:
 subprocess.run([sys.executable,'-B','-m','ptcg_lab.package_probe','--config',str(base/'probe-config.json'),'--output',str(out)],check=True,timeout=1500)
 m=json.loads((out/'metrics.json').read_text());assert m['complete'] and m['linux_execution_observed'] and m['cpu_only_observed'] and m['all_observed_actions_match_source']
 assert m['peak_rss_bytes']<12*1024**3 and m['max_cumulative_round_seconds']<300
 (base/'ACCEPTED.json').write_text(json.dumps({'accepted':True,'platform':platform.platform(),'cpu_affinity':sorted(os.sched_getaffinity(0)),'metrics':m},indent=2))
 print(json.dumps(m))
except Exception:
 (base/'FAILURE.txt').write_text(traceback.format_exc());raise
