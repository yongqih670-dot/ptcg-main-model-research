"""Run one registered bounded case; always retain a failure receipt."""
import argparse,subprocess,sys,time,math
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

def post_wrapper_CPU_overhead(root,receipt):
 """Book only outer preparation/closing time, once, at an idle boundary."""
 root=Path(root);receipt=Path(receipt);row=read_json(receipt)
 config=read_json(root/row['config'])
 if config.get('forward_phase')!='NT1':raise ValueError('NT1 wrapper accounting only')
 if row.get('wrapper_seconds') is None:return None
 duration=row['wrapper_seconds']
 if type(duration) not in (int,float) or not math.isfinite(duration) or duration<0:raise ValueError('Finite measured wrapper duration required')
 state_path=root/'research/autonomy/state.json';state=read_json(state_path)
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Wrapper overhead posts only after the child is reconciled')
 phase=state['forward_phases']['NT1'];ref={'path':receipt.relative_to(root).as_posix(),'sha256':sha256(receipt)}
 if any(x.get('case')==ref for x in phase.get('wrapper_CPU_receipts',[])):return None
 for prior in phase.get('terminal_support_CPU_receipts',[]):
  cost=read_json(root/prior['path'])
  if any(x.get('evidence')==ref for x in cost.get('cases',[])):return None
 gross=0.
 if row.get('run_id'):
  attempts_path=root/'runs'/row['run_id']/'attempts.json'
  if sha256(attempts_path)!=row['attempts_sha256']:raise ValueError('Original attempt receipt changed')
  # seconds is gross child wall time; verified shared waits must never be
  # charged again as wrapper overhead merely because net execution is lower.
  gross=sum(a['seconds'] for a in read_json(attempts_path))
 amount=max(0.,duration-gross)
 path=receipt.with_name(receipt.stem+'-CPU-overhead.json')
 cost={'at':utcnow(),'case':ref,'measured_wrapper_seconds':duration,'already_booked_gross_child_seconds':gross,
  'additional_CPU_seconds':amount,'verified_shared_wait_not_recharged':True,'charged_exactly_once':True}
 if path.exists():
  old=read_json(path)
  if any(old.get(k)!=cost[k] for k in ('case','measured_wrapper_seconds','already_booked_gross_child_seconds','additional_CPU_seconds')):
   raise ValueError('Immutable wrapper overhead receipt differs')
 else:atomic_json(path,cost)
 phase.setdefault('wrapper_CPU_receipts',[]).append({'case':ref,'cost':{'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}})
 state['budget_used']['cpu_job_wall_hours']+=amount/3600
 atomic_json(state_path,state)
 return cost

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--label',required=True)
 parser.add_argument('--wall-seconds',required=True,type=int);parser.add_argument('--hypothesis',required=True);parser.add_argument('--research',action='store_true')
 args=parser.parse_args();config=read_json(root/args.config)
 if config.get('forward_phase')!='NT1':raise ValueError('This finite wrapper is NT1 only')
 folder=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109/case-execution';folder.mkdir(exist_ok=True)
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
 atomic_json(receipt,row);post_wrapper_CPU_overhead(root,receipt)
 print(__import__('json').dumps(row,ensure_ascii=False),flush=True)
 raise SystemExit(result.returncode)

if __name__=='__main__':main()
