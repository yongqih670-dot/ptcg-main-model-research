from pathlib import Path
import ast,gzip,hashlib,json,shutil,tarfile,datetime
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[2]
stage=BASE/'contents'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
pending=list((stage/'ptcg_lab').glob('*.py'));seen=set()
while pending:
 p=pending.pop();rel=p.relative_to(stage)
 if rel in seen:continue
 seen.add(rel)
 for node in ast.walk(ast.parse(p.read_text(encoding='utf-8-sig'))):
  if not isinstance(node,ast.ImportFrom) or not node.level or not node.module:continue
  parent=p.parent
  for _ in range(node.level-1):parent=parent.parent
  target=parent.joinpath(*node.module.split('.')).with_suffix('.py')
  src=ROOT/target.relative_to(stage)
  if src.is_file():
   if not target.exists():target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,target)
   pending.append(target)
manifest=json.loads((stage/'package-manifest.json').read_text())
manifest['files']={p.relative_to(stage).as_posix():sha(p) for p in sorted(stage.rglob('*')) if p.is_file() and p.name!='package-manifest.json' and '__pycache__' not in p.parts}
manifest['scope']='One explicitly authorized Kaggle platform trial; scientific promotion is not claimed.'
write(stage/'package-manifest.json',manifest)
archive=BASE/'submission.tar.gz'
with archive.open('wb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz,tarfile.open(fileobj=gz,mode='w') as tf:
 for name in sorted(list(manifest['files'])+['package-manifest.json']):
  p=stage/name;info=tf.gettarinfo(str(p),arcname=name);info.mtime=0;info.uid=info.gid=0;info.uname=info.gname='';info.mode=0o644
  with p.open('rb') as f:tf.addfile(info,f)
write(BASE/'trial-authorization.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'user_instruction':'那就提交，同时同步最新结果到GitHub仓库','scope':'One Kaggle version28 trial and curated GitHub results update; no training; no champion promotion; no full data or recovery upload','archive_sha256':sha(archive),'model_sha256':manifest['model_sha256'],'final_strength_verified':False,'previous_scientific_result_preserved':True})
dataset=BASE/'private-dataset';dataset.mkdir(exist_ok=True)
shutil.copy2(archive,dataset/'submission.tar.gz')
for name in ['package_probe.py','evaluate.py']:shutil.copy2(ROOT/'ptcg_lab'/name,dataset/name)
write(dataset/'dataset-metadata.json',{'title':'PTCG TR13 v28 private deployment probe','id':'shamehe/ptcg-tr13-v28-private-probe','licenses':[{'name':'other'}]})
kernel=BASE/'private-kernel';kernel.mkdir(exist_ok=True)
write(kernel/'kernel-metadata.json',{'id':'shamehe/ptcg-tr13-v28-linux-probe','title':'PTCG TR13 v28 Linux probe','code_file':'probe.py','language':'python','kernel_type':'script','is_private':True,'enable_gpu':False,'enable_internet':False,'dataset_sources':['shamehe/ptcg-tr13-v28-private-probe'],'competition_sources':[],'kernel_sources':[]})
script='''import os,sys,json,hashlib,tarfile,shutil,time,platform,subprocess,traceback
from pathlib import Path
os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
os.sched_setaffinity(0,set(sorted(os.sched_getaffinity(0))[:2]))
base=Path('/kaggle/working'); source=base/'source';source.mkdir(exist_ok=True)
inp=next(Path('/kaggle/input').rglob('submission.tar.gz')).parent
archive=inp/'submission.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest()==ARCHIVE_SHA
with tarfile.open(archive) as tf:
 for m in tf.getmembers():
  assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
 tf.extractall(source)
for n in ['package_probe.py','evaluate.py']:shutil.copy2(inp/n,source/'ptcg_lab'/n)
sys.path.insert(0,str(source));os.chdir(source)
spec=json.loads((source/'agent-spec.json').read_text())
out=base/'tr13-linux-probe';out.mkdir(exist_ok=True)
config={'candidate':spec,'reference':spec,'series_count':4,'policy_seed':2026103100,'archive_path':str(archive),'archive_sha256':ARCHIVE_SHA}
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
'''.replace('ARCHIVE_SHA',repr(sha(archive)))
(kernel/'probe.py').write_text(script,encoding='utf-8')
print(json.dumps({'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),'inference_files':len(manifest['files'])}))
