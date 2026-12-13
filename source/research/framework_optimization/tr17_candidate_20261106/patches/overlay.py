"""Check or apply exact candidate bytes to a registered disposable source tree."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PROJECT=ROOT.parents[2]
CHANGED=('ptcg_lab/tr17_rl_core.py','ptcg_lab/tr17_train.py','ptcg_lab/tr17_action_plan.py')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--request',type=Path);p.add_argument('--apply',action='store_true');args=p.parse_args()
    manifest=json.loads((ROOT/'patches/change-manifest.json').read_text('utf-8'))
    for row in manifest['changes']:
        if row['before_sha256'] is not None:assert sha(ROOT/'baseline'/row['path'])==row['before_sha256']
        assert sha(ROOT/'candidate'/row['path'])==row['after_sha256']
    if not args.apply:
        print(json.dumps({'status':'PATCH_BYTES_VERIFIED','production_changed':False,'default_flag':False}));return
    if args.request is None:raise SystemExit('New sole-controller request required')
    spec=importlib.util.spec_from_file_location('acceptance',ROOT/'benchmarks/acceptance_runner.py')
    gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
    request=json.loads(args.request.read_text('utf-8'));gate.validate(request,role='sole_research_controller')
    destination=(PROJECT/request['output_root']/'source').resolve()
    if not destination.is_relative_to(ROOT/'future_acceptance'):raise SystemExit('Disposable destination escaped')
    # Read/verify every target first. No fuzzy patch or automatic repair chase.
    for row in manifest['changes']:
        target=destination/row['path']
        if target.is_symlink():raise SystemExit('Linked source target forbidden')
        for parent in target.parents:
            if parent==ROOT:break
            if parent.is_symlink():raise SystemExit('Linked source ancestor forbidden')
        before=row['before_sha256']
        if before is None:
            if target.exists():raise SystemExit('New module collision')
        elif not target.is_file() or sha(target)!=before:raise SystemExit('Baseline source drift; rebase and reaccept')
    for row in manifest['changes']:
        target=destination/row['path'];target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ROOT/'candidate'/row['path']).read_bytes())
    print(json.dumps({'status':'ISOLATED_OVERLAY_APPLIED','destination':str(destination),'runtime_enabled':False}))

if __name__=='__main__':main()
