"""Restore one selected source occurrence from the verified immutable pool."""
from pathlib import Path, PurePosixPath
import argparse, gzip, hashlib, json

ap=argparse.ArgumentParser();ap.add_argument('--source-path',required=True)
ap.add_argument('--objects',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
args=ap.parse_args();repo=Path(__file__).resolve().parents[1]
rows=json.loads((repo/'manifests/data-files.json').read_text(encoding='utf-8'))
row=next(r for r in rows if r['source_path']==args.source_path)
if args.output.exists():raise SystemExit('Refusing to overwrite existing output')
obj=args.objects/row['object_name'];args.output.parent.mkdir(parents=True,exist_ok=True)
tmp=args.output.with_suffix(args.output.suffix+'.part')
h=hashlib.sha256();n=0
with gzip.open(obj,'rb') as src,tmp.open('xb') as dst:
    while b:=src.read(1024*1024):dst.write(b);h.update(b);n+=len(b)
if (h.hexdigest(),n)!=(row['raw_sha256'],row['raw_bytes']):raise SystemExit('Raw SHA/size mismatch; temporary file retained')
tmp.replace(args.output)
print(json.dumps({'restored':str(args.output),'sha256':h.hexdigest(),'bytes':n}))
