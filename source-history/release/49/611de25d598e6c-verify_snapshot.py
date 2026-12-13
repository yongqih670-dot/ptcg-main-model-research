"""Verify downloaded Release parts; optionally extract the bounded object pool.

No torch/pickle loading or experiment execution. Python standard library only.
"""
import argparse, gzip, hashlib, json, tarfile
from pathlib import Path

def digest(stream):
    h=hashlib.sha256();n=0
    while b:=stream.read(1024*1024):h.update(b);n+=len(b)
    return h.hexdigest(),n
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--assets',type=Path,required=True)
    ap.add_argument('--objects-out',type=Path);ap.add_argument('--verify-raw',action='store_true')
    args=ap.parse_args();repo=Path(__file__).resolve().parents[1]
    assets=json.loads((repo/'manifests/release-assets.json').read_text(encoding='utf-8'))
    objects={r['object_name']:r for r in json.loads((repo/'manifests/data-objects.json').read_text(encoding='utf-8'))}
    seen=set();total=0
    for asset in assets:
        path=args.assets/asset['name']
        with path.open('rb') as f:sha,size=digest(f)
        if (sha,size)!=(asset['sha256'],asset['bytes']):raise ValueError('Release part hash/size differs: '+asset['name'])
        if asset.get('kind')!='data_objects_tar':continue
        with tarfile.open(path,'r|') as tar:
            for member in tar:
                if not member.isfile() or not member.name.startswith('objects/'):raise ValueError('Unexpected archive member')
                name=member.name[len('objects/'):]
                if '/' in name or '\\' in name or name not in objects or name in seen:raise ValueError('Invalid/duplicate object')
                row=objects[name]
                if member.size!=row['storage_bytes']:raise ValueError('Object size differs')
                stream=tar.extractfile(member)
                if args.objects_out:
                    args.objects_out.mkdir(parents=True,exist_ok=True)
                    target=args.objects_out/name
                    if target.exists():
                        with target.open('rb') as f:
                            if digest(f)!=(row['storage_sha256'],row['storage_bytes']):raise ValueError('Refusing to overwrite different existing object')
                    else:
                        # A new temporary file only; an interrupted extraction is
                        # never published as a complete object.
                        tmp=target.with_suffix('.part')
                        with tmp.open('wb') as dst:
                            h=hashlib.sha256();n=0
                            while b:=stream.read(1024*1024):dst.write(b);h.update(b);n+=len(b)
                        if (h.hexdigest(),n)!=(row['storage_sha256'],row['storage_bytes']):raise ValueError('Encoded object mismatch')
                        tmp.replace(target)
                    if args.verify_raw:
                        with gzip.open(target,'rb') as f:
                            if digest(f)!=(row['raw_sha256'],row['raw_bytes']):raise ValueError('Raw object mismatch')
                else:
                    if digest(stream)!=(row['storage_sha256'],row['storage_bytes']):raise ValueError('Encoded object mismatch')
                seen.add(name);total+=row['raw_bytes']
    if seen!=set(objects):raise ValueError('Missing objects: '+str(len(set(objects)-seen)))
    print(json.dumps({'verified_objects':len(seen),'raw_bytes':total,'all_parts_and_encoded_SHA_verified':True,'raw_SHA_verified':bool(args.verify_raw and args.objects_out)}))
if __name__=='__main__':main()
