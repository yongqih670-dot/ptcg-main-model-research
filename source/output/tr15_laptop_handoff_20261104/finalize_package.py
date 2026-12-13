"""Manifest and final ZIP builder for the isolated transfer package."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import zipfile
from datetime import datetime, timezone

OUT=Path(__file__).resolve().parent
PACK=OUT/'PTCG_TR15_Laptop_AB'

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(2**20),b''):h.update(block)
    return h.hexdigest()

def manifest():
    files=[];python_count=0;json_count=0
    for p in sorted(PACK.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(PACK).as_posix()
        if rel=='MANIFEST.json':continue
        if any(x in p.parts for x in ('__pycache__','.git','work','.venv')):
            raise ValueError('Unintended generated files in package: '+rel)
        if p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8-sig'));python_count+=1
        if p.suffix=='.json':json.loads(p.read_text(encoding='utf-8-sig'));json_count+=1
        if p.suffix.lower() in ('.key','.pem','.pfx') or p.name.lower() in ('kaggle.json','.env','id_rsa','id_ed25519'):
            raise ValueError('Unexpected credential-like file: '+rel)
        files.append({'path':rel,'bytes':p.stat().st_size,'sha256':sha(p)})
    value={'schema':1,'created_at_utc':datetime.now(timezone.utc).isoformat(),
           'package':'PTCG_TR15_Laptop_AB','manifest_excludes_itself':True,'files':files}
    (PACK/'MANIFEST.json').write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return {'files':len(files),'python_syntax_checked':python_count,'json_parsed':json_count,
            'bytes':sum(x['bytes'] for x in files),'manifest_sha256':sha(PACK/'MANIFEST.json')}

def archive():
    dest=OUT/'PTCG_TR15_Laptop_AB_20261104.zip'
    if dest.exists():raise ValueError('Final ZIP exists; refusing silent overwrite')
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for p in sorted(PACK.rglob('*')):
            if p.is_file():
                # Reuse already verified gzip archival bytes without recompression.
                z.write(p,arcname='PTCG_TR15_Laptop_AB/'+p.relative_to(PACK).as_posix(),
                        compress_type=zipfile.ZIP_STORED if p.suffix=='.gz' else zipfile.ZIP_DEFLATED)
    expected=json.loads((PACK/'MANIFEST.json').read_text(encoding='utf-8'))['files']
    with zipfile.ZipFile(dest) as z:
        assert len(z.namelist())==len(expected)+1
        for row in expected:
            name='PTCG_TR15_Laptop_AB/'+row['path'];h=hashlib.sha256();count=0
            with z.open(name) as f:
                for block in iter(lambda:f.read(2**20),b''):h.update(block);count+=len(block)
            assert (h.hexdigest(),count)==(row['sha256'],row['bytes']),name
        assert z.read('PTCG_TR15_Laptop_AB/MANIFEST.json')==(PACK/'MANIFEST.json').read_bytes()
    digest=sha(dest)
    (OUT/(dest.name+'.sha256')).write_text(digest+'  '+dest.name+'\n',encoding='ascii')
    receipt={'complete':True,'zip':str(dest),'zip_bytes':dest.stat().st_size,'zip_sha256':digest,
             'zip_members_all_SHA256_read_back_verified':True,'members':len(expected)+1,
             'at':datetime.now(timezone.utc).isoformat()}
    (OUT/'ZIP_VALIDATION.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return receipt

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['manifest','zip']);a=p.parse_args()
    print(json.dumps(manifest() if a.action=='manifest' else archive(),ensure_ascii=False,indent=2))
