"""Run one registered bounded case; always retain a failure receipt."""
import argparse,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow,sha256

def case_receipt(root,label,config_path,run_id,exit_code,seconds,log):
 root=Path(root);config=read_json(root/config_path)
 row={'at':utcnow(),'label':label,'config':config_path,'run_id':run_id,'exit_code':exit_code,
  'wrapper_seconds':seconds,'full_log':Path(log).relative_to(root).as_posix(),'engineering_only':config['engineering_only']}
 if run_id:
  run=root/'runs'/run_id;path=run/'attempts.json';attempts=read_json(path) if path.exists() else []
  metrics_path=run/'metrics.json';metrics=read_json(metrics_path) if metrics_path.exists() else {}
  row.update(status=attempts[-1]['status'] if attempts else 'runner_failed_before_attempt_receipt',
   charged_seconds=attempts[-1].get('counted_execution_seconds',attempts[-1]['seconds']) if attempts else None,
   complete=bool(metrics.get('complete')),actual_unique=metrics.get('unique_PPO_trained_decisions'),
   metrics_missing=not metrics_path.exists(),attempts_sha256=sha256(path) if path.exists() else None)
 return row

def main():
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
 row=case_receipt(root,args.label,args.config,run_id,result.returncode,time.monotonic()-started,log)
 atomic_json(receipt,row);print(__import__('json').dumps(row,ensure_ascii=False),flush=True)
 raise SystemExit(result.returncode)

if __name__=='__main__':main()
