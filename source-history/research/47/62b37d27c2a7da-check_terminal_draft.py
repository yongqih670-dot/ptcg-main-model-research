"""Targeted regression of the observed fee/remote-stop ordering failure."""
import argparse,ast,datetime,hashlib,importlib.util,json,sys,tempfile,time,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
DRAFT=ROOT/'reports/next-revision-draft'
spec=importlib.util.spec_from_file_location('actual_terminal_draft',DRAFT/'fenced_terminal_support.py')
support=importlib.util.module_from_spec(spec);spec.loader.exec_module(support)

def final_block(path):
 tree=ast.parse(path.read_text(encoding='utf-8'))
 main=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='main')
 statement=next(x for x in main.body if isinstance(x,ast.Try))
 return compile(ast.fix_missing_locations(ast.Module(body=statement.finalbody,type_ignores=[])),str(path),'exec')

def simulate(code,*,cleanup='PASS'):
 with tempfile.TemporaryDirectory() as directory:
  out=Path(directory);lock=out/'lock';owner={'pid':8123,'created':42}
  lock.write_text(json.dumps(owner));events=[];clock=[100]
  def finish(packet,out):
   events.append('cleanup');clock[0]+=23
   if cleanup=='FAIL':raise TimeoutError('No exact remote terminal proof')
   return {'terminal_proven':True}
  environment={'terminal':False,'launched':True,'packet':{},'out':out,'lock':lock,'owner':owner,
               'json':json,'a':types.SimpleNamespace(kind='GPU'),'case':'isolated-original-case',
               'time':types.SimpleNamespace(monotonic=lambda:clock[0]),'start':0}
  module=types.ModuleType('fenced_terminal_support');module.finish_failed_exchange=finish
  with patch.dict(sys.modules,{'fenced_terminal_support':module}):
   try:
    try:raise MemoryError('Local8GiB host reserve during full archive')
    finally:exec(code,environment)
   except MemoryError as error:original_error=str(error)
   else:raise AssertionError('Original resource failure was swallowed')
  return {'receipt':json.loads((out/'receipt.json').read_text()),'lock_retained':lock.exists(),
          'cleanup_error_retained':(out/'failed-exchange-terminal-error.json').exists(),
          'original_error':original_error,'events':events}

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--label',default='1');args=parser.parse_args()
 if not args.label.isdecimal():raise ValueError('Unique numeric proof label required')
 started=time.monotonic();rows=[]
 def check(name,condition):
  assert condition,name
  rows.append({'name':name,'status':'PASS'})
 old=simulate(final_block(ROOT/'run_job.py'))
 new=simulate(final_block(DRAFT/'run_job.py'))
 failed=simulate(final_block(DRAFT/'run_job.py'),cleanup='FAIL')
 check('Observed old failure reproduces: fee closed without cleanup and lock retained',old['events']==[] and old['lock_retained'] and not old['receipt']['terminal_proven'])
 check('Successful exact terminal support precedes new receipt and includes all23seconds',new['events']==['cleanup'] and new['receipt']['charged_seconds']==123 and new['receipt']['terminal_proven'])
 check('Original MemoryError survives successful cleanup',new['original_error']==old['original_error'])
 check('Exact owned lock released only after proven terminal',not new['lock_retained'])
 check('Unproven cleanup retains lock, original failure, and failed-proof evidence',failed['lock_retained'] and not failed['receipt']['terminal_proven'] and failed['cleanup_error_retained'] and failed['original_error']==old['original_error'])
 packet={'case':'framework-v4-test','suffix':'test','worker':'checkpoint_watchdog.py','manifest_sha256':'manifest','project_id':'project'}
 for label,changes,reject in [('exact',{},False),('foreign_case',{'case':'foreign'},True),('foreign_manifest',{'manifest_sha256':'foreign'},True),('terminal_missing',{'terminal_proven':False},True),('cgroup_nonempty',{'empty_owned_cgroup':False},True)]:
  proof={'case':packet['case'],'manifest_sha256':packet['manifest_sha256'],'terminal_proven':True,'empty_owned_cgroup':True,**changes}
  def run(command,**kwargs):
   assert kwargs['timeout']==30
   assert json.loads(kwargs['input'])==packet
   return types.SimpleNamespace(returncode=0,stdout=json.dumps(proof),stderr='')
  with tempfile.TemporaryDirectory() as directory:
   try:support.finish_failed_exchange(packet,Path(directory),run=run)
   except ValueError:rejected=True
   else:rejected=False
   check('Client terminal proof '+label,rejected==reject)
 # Assertions must execute before the first and only remote mutation. This is
 # supplemented by actual CPU process/cgroup acceptance, not a server proof.
 check('Draft and embedded remote code parse',bool(ast.parse(support.CODE)))
 result={'status':'PASS','checks':rows,'actual_wall_seconds':time.monotonic()-started,
         'real_remote_CPU_acceptance_still_required':True,'unactivated':True,
         'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
         'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DRAFT.glob('*.py')}}
 target=ROOT/'reports'/('TERMINAL_DRAFT_TARGETED_REGRESSIONS.json' if args.label=='1' else 'TERMINAL_DRAFT_TARGETED_REGRESSIONS-'+args.label+'.json')
 with target.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
 print(json.dumps({'status':result['status'],'checks':len(rows),'unactivated':True,'remote_acceptance_pending':True}))
if __name__=='__main__':main()
