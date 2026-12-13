"""Copy verified installed CUDA Torch into an independent project environment.

No global package is changed. Dependency files are copied from the project's
CPU environment; CUDA Torch itself comes from the already working local global
installation. No symlink/system-site-packages dependency remains. Every copied
file is hash-checked and recorded; out-of-site-packages console scripts are
explicitly omitted because training invokes Python modules directly.
"""
import importlib.metadata as metadata
import json
import os
import shutil
import sys
import venv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,sha256,utcnow,read_json


def copy_distribution(dist,destination,records):
    origin=Path(dist.locate_file('')).resolve();skipped=[]
    for item in dist.files or []:
        source=Path(dist.locate_file(item)).resolve();target=(destination/str(item)).resolve()
        if origin not in source.parents or destination not in target.parents:
            skipped.append(str(item));continue
        if not source.is_file():raise RuntimeError('Distribution record file missing: '+str(source))
        target.parent.mkdir(parents=True,exist_ok=True);before=sha256(source)
        shutil.copy2(source,target)
        after=sha256(target)
        if before!=after:raise RuntimeError('Copied package file differs')
        records[str(target.relative_to(ROOT))]={'sha256':after,'source':str(source),'bytes':target.stat().st_size}
    return skipped


def main():
    target=ROOT/'.venv-gpu'
    if target.exists():raise RuntimeError('Independent GPU environment already exists; inspect its manifest before reuse')
    global_site=Path(sys.base_prefix)/'Lib/site-packages'
    torch=next(d for d in metadata.distributions(path=[str(global_site)]) if d.metadata['Name'].lower()=='torch')
    if torch.version!='2.11.0+cu128':raise RuntimeError('Unexpected CUDA donor version')
    selected=[metadata.distribution(n) for n in ['numpy','filelock','fsspec','jinja2','MarkupSafe','mpmath','networkx','sympy','typing_extensions']]
    selected.append(torch)
    total=sum(Path(d.locate_file(f)).stat().st_size for d in selected for f in d.files or [] if Path(d.locate_file(f)).is_file())
    policy=read_json(ROOT/'research/autonomy/policy.json')
    from scripts.run_experiment import artifact_gib
    if artifact_gib()+total/2**30>policy['budget']['new_workspace_artifacts_gib_max'] or shutil.disk_usage(ROOT).free-total<policy['budget']['disk_free_gib_min']*2**30:
        raise RuntimeError('Insufficient artifact or disk budget for independent CUDA runtime')
    venv.EnvBuilder(with_pip=True,system_site_packages=False).create(target)
    destination=(target/'Lib/site-packages').resolve();files={};packages={};skipped={}
    for dist in selected:
        name=dist.metadata['Name'];packages[name]=dist.version
        skipped[name]=copy_distribution(dist,destination,files)
        print(json.dumps({'copied_distribution':name,'version':dist.version,'total_verified_files':len(files)}),flush=True)
    atomic_json(ROOT/'research/environment/gpu-runtime-copy.json',{'at':utcnow(),'python':str(target/'Scripts/python.exe'),
        'method':'independent copies, not system-site-packages; all copied file hashes verified',
        'packages':packages,'files':files,'omitted_console_script_paths':skipped,'validation':'CUDA smoke pending'})
    print(json.dumps({'total_verified_files':len(files),'bytes':sum(f['bytes'] for f in files.values())}),flush=True)


if __name__=='__main__':main()
