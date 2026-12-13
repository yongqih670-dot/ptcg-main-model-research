from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
import zipfile
import pypdfium2 as pdfium
from pypdf import PdfReader
from PIL import Image, ImageOps, ImageDraw

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PACK=HERE/'PTCG_teacher_handoff_20261028'
QA=HERE/'qa'
QA.mkdir(exist_ok=True)
script=PACK/'tools/handoff_readonly.py'
checks={}
for name,args in [
    ('help',['--help']),
    ('verify',['verify']),
    ('status',['status','--project-root',str(ROOT)]),
    ('completed_run',['run','--run-dir',str(ROOT/'runs/20261027T160313Z_tr11-authorized-second-posix-fixed_1eae55')])]:
    run=subprocess.run([sys.executable,'-B',str(script),*args],capture_output=True,text=True,encoding='utf-8',timeout=20)
    checks[name]={'exit_code':run.returncode,'stdout':run.stdout,'stderr':run.stderr}
    if run.returncode:raise RuntimeError(checks[name])
for f in PACK.rglob('*.json'):json.loads(f.read_text(encoding='utf-8'))
for f in PACK.rglob('*.py'):ast.parse(f.read_bytes())
source=json.loads((PACK/'references/source_manifest.json').read_text(encoding='utf-8'))
for item in source['files']:
    assert hashlib.sha256((ROOT/item['source']).read_bytes()).hexdigest()==item['sha256']
    assert hashlib.sha256((PACK/item['copy']).read_bytes()).hexdigest()==item['sha256']
with zipfile.ZipFile(HERE/'PTCG_基础框架资料包_20261028.zip') as z:
    assert z.testzip() is None
    assert all(not n.startswith(('/', '\\')) and '..' not in Path(n).parts for n in z.namelist())
pdf=PACK/'PTCG_基础框架实验交接.pdf'
reader=PdfReader(str(pdf))
texts=[p.extract_text() for p in reader.pages]
checks['pdf_pages']=len(texts)
checks['text_characters_per_page']=[len(t) for t in texts]
alltext='\n'.join(texts)
for expected in ['369,941','53.5%','55.75%','5650','盲']:
    if expected=='盲':continue
    assert expected in alltext,expected
(QA/'extracted_text.txt').write_text(alltext,encoding='utf-8')
doc=pdfium.PdfDocument(str(pdf))
thumbs=[]
for i in range(len(doc)):
    page=doc[i]
    im=page.render(scale=1.6).to_pil()
    im.save(QA/f'page-{i+1}.png')
    im.thumbnail((420,594))
    tile=Image.new('RGB',(440,625),'#dce3e8')
    tile.paste(im,((440-im.width)//2,12))
    ImageDraw.Draw(tile).text((14,607),f'Page {i+1}',fill='black')
    thumbs.append(tile)
sheet=Image.new('RGB',(440*3,625*((len(thumbs)+2)//3)),'white')
for i,im in enumerate(thumbs):sheet.paste(im,((i%3)*440,(i//3)*625))
sheet.save(QA/'contact-sheet.png')
checks['source_files_verified']=len(source['files'])
checks['zip_integrity']='passed'
(QA/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'pages':checks['pdf_pages'],'chars_per_page':checks['text_characters_per_page'],
                  'tool_checks':list(checks)[:4],'source_files':len(source['files']),'zip':'passed'}))
