"""Run one already registered bounded case; keep verbose runner output on disk."""
import argparse,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow
parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--label',required=True)
parser.add_argument('--wall-seconds',required=True,type=int);parser.add_argument('--hypothesis',required=True);parser.add_argument('--research',action='store_true')
args=parser.parse_args();config=read_json(root/args.config)
if config.get('forward_phase')!='TR17':raise ValueError('This finite wrapper is TR17 only')
folder=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104/case-execution';folder.mkdir(exist_ok=True)
log=folder/(args.label+'.log');receipt=folder/(args.label+'.json')
if receipt.exists():raise ValueError('Immutable executed case label already exists; never silently retry')
before=read_json(root/'research/autonomy/state.json').get('last_run_id');started=time.monotonic()
command=[sys.executable,'-X','utf8',str(root/'scripts/run_experiment.py'),'--config',args.config,'--label',args.label,
 '--wall-seconds',str(args.wall_seconds),'--hypothesis',args.hypothesis]
if args.research:command.append('--research')
with log.open('xb') as stream:result=subprocess.run(command,cwd=root,stdout=stream,stderr=subprocess.STDOUT)
state=read_json(root/'research/autonomy/state.json');run_id=state.get('last_run_id')
if run_id==before:run_id=None
row={'at':utcnow(),'label':args.label,'config':args.config,'run_id':run_id,'exit_code':result.returncode,
 'wrapper_seconds':time.monotonic()-started,'full_log':log.relative_to(root).as_posix()}
if run_id:
 run=root/'runs'/run_id;attempts=read_json(run/'attempts.json');metrics=read_json(run/'metrics.json')
 row.update(status=attempts[-1]['status'],charged_seconds=attempts[-1].get('counted_execution_seconds',attempts[-1]['seconds']),
  complete=metrics.get('complete'),actual_unique=metrics.get('unique_PPO_trained_decisions'),engineering_only=metrics.get('engineering_only'))
atomic_json(receipt,row);print(__import__('json').dumps(row,ensure_ascii=False),flush=True)
raise SystemExit(result.returncode)
