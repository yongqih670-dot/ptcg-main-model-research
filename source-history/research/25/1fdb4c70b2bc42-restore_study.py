"""Restore one experiment using its manifest, relative workspace paths and SHA-256."""
import argparse
import hashlib
import json
import shutil
import zipfile
from contextlib import ExitStack
from pathlib import Path


def restore(manifest, volumes, destination, upstream_locations):
    data=json.loads(manifest.read_bytes())
    locations=json.loads(upstream_locations.read_bytes())["volumes"] if upstream_locations else {}
    with ExitStack() as stack:
        archives={}
        for name,(volume,size,expected) in data["files"].items():
            target=(destination/name).resolve()
            if destination.resolve() not in target.parents or target.exists():
                raise ValueError(f"Unsafe or occupied restore path: {name}")
            source=Path(locations.get(volume,volumes/volume))
            if volume==expected+".zip":
                fp=source.open("rb")
            else:
                if volume not in archives:
                    archives[volume]=stack.enter_context(zipfile.ZipFile(source))
                fp=archives[volume].open(name)
            target.parent.mkdir(parents=True,exist_ok=True)
            with fp,target.open("xb") as out:
                shutil.copyfileobj(fp,out,1024*1024)
            with target.open("rb") as out:
                digest=hashlib.sha256()
                for block in iter(lambda:out.read(1024*1024),b""):
                    digest.update(block)
                if target.stat().st_size!=size or digest.hexdigest()!=expected:
                    raise ValueError(f"Failed restore verification: {name}")
    print(f"Restored and verified {len(data['files'])} files for {data['study']}")


if __name__=="__main__":
    app=argparse.ArgumentParser(description=__doc__)
    app.add_argument("manifest",type=Path)
    app.add_argument("volumes",type=Path)
    app.add_argument("empty_destination",type=Path)
    app.add_argument("--upstream-locations",type=Path)
    args=app.parse_args()
    restore(args.manifest,args.volumes,args.empty_destination,args.upstream_locations)
