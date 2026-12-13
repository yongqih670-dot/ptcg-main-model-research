"""Prepare only the explicitly authorized TR16 inference submission and Linux probe."""
from pathlib import Path
import ast, datetime, gzip, hashlib, json, shutil, tarfile

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[2]
OLD=BASE.parent/'tr13-v28-trial-20261031'
stage=BASE/'contents'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert not (BASE/'trial-authorization.json').exists()
pending=list((stage/'ptcg_lab').glob('*.py')); seen=set()
while pending:
 p=pending.pop()
 if p in seen: continue
 seen.add(p)
 for node in ast.walk(ast.parse(p.read_text(encoding='utf-8-sig'))):
  if not isinstance(node,ast.ImportFrom) or not node.level or not node.module: continue
  parent=p.parent
  for _ in range(node.level-1): parent=parent.parent
  target=parent.joinpath(*node.module.split('.')).with_suffix('.py')
  source=ROOT/target.relative_to(stage)
  if source.is_file():
   if not target.exists(): target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
   pending.append(target)
manifest=json.loads((stage/'package-manifest.json').read_text())
manifest['files']={p.relative_to(stage).as_posix():sha(p) for p in sorted(stage.rglob('*')) if p.is_file() and p.name!='package-manifest.json' and '__pycache__' not in p.parts}
manifest['scope']='User-authorized TR16 v107 Kaggle platform trial; no scientific promotion; inference files only.'
write(stage/'package-manifest.json',manifest)
archive=BASE/'submission.tar.gz'
with archive.open('wb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz,tarfile.open(fileobj=gz,mode='w') as tf:
 for name in sorted(list(manifest['files'])+['package-manifest.json']):
  p=stage/name
  assert not p.is_symlink()
  info=tf.gettarinfo(str(p),arcname=name);info.mtime=0;info.uid=info.gid=0;info.uname=info.gname='';info.mode=0o644
  with p.open('rb') as f: tf.addfile(info,f)
digest=sha(archive)
assert manifest['model_sha256']=='0ada280a371f7e59d948890016adf9f1e6bf05ebbc4e3bffc03f733947586707'
write(BASE/'trial-authorization.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'user_instruction':'将TR16提交到kaggle榜看看情况','scope':'One TR16 v107 platform trial and necessary package verification. No training, champion promotion, full training or recovery data upload.','archive_sha256':digest,'model_sha256':manifest['model_sha256'],'final_strength_verified':False,'scientific_result':'inconclusive','pending_4174_unoptimized':True})
dataset=BASE/'private-dataset';dataset.mkdir()
shutil.copy2(archive,dataset/'submission.tar.gz')
for name in ('package_probe.py','evaluate.py'): shutil.copy2(ROOT/'ptcg_lab'/name,dataset/name)
write(dataset/'dataset-metadata.json',{'title':'PTCG TR16 v107 private deployment probe','id':'shamehe/ptcg-tr16-v107-private-probe','licenses':[{'name':'other'}]})
kernel=BASE/'private-kernel';kernel.mkdir()
meta=json.loads((OLD/'private-kernel/kernel-metadata.json').read_text())
meta.update(id='shamehe/ptcg-tr16-v107-linux-probe',title='PTCG TR16 v107 Linux probe',dataset_sources=['shamehe/ptcg-tr16-v107-private-probe'])
write(kernel/'kernel-metadata.json',meta)
script=(OLD/'private-kernel/probe.py').read_text(encoding='utf-8')
script=script.replace('20752e097d54be4dabef77576f21395065b7c598d0f12eade04c0ce668a2b2c7',digest).replace('tr13-linux-probe','tr16-linux-probe')
(kernel/'probe.py').write_text(script,encoding='utf-8')
submit=(OLD/'submit_once.py').read_text(encoding='utf-8').replace('TR13-v28-206957-','TR16-v107-839120-')
(BASE/'submit_once.py').write_text(submit,encoding='utf-8')
write(BASE/'PREPARED.json',{'archive_sha256':digest,'archive_bytes':archive.stat().st_size,'files':len(manifest['files']),'original_registered_model_sha256':manifest['model_sha256'],'original_sources_unchanged':True})
print((BASE/'PREPARED.json').read_text())
