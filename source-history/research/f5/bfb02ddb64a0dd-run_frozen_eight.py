"""One finite serial executor for the already frozen eight logical cases."""
import datetime,json,subprocess,sys,time
from pathlib import Path
from performance import ROOT,ORDER,read,check_sources,registrations,validate_complete
protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
if registrations():raise ValueError('Never restart a partly executed frozen eight-case batch')
started=time.monotonic();maximum=sum(4*x['bounded_case_seconds'] for x in protocol['cost_forecast'].values())+8*360
with (ROOT/'reports/FROZEN_BATCH_START.json').open('x') as f:json.dump({'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'maximum_seconds':maximum,'exact_order':ORDER,'science_credit':0},f,indent=2)
for index,item in enumerate(ORDER):
 check_sources(protocol)
 seconds=protocol['cost_forecast'][item['arm']]['bounded_case_seconds']
 if time.monotonic()-started+seconds+180>maximum:raise TimeoutError('Finite full batch wall envelope')
 command=[sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py',item['arm'],item['variant'],'--kind','GPU','--seconds',str(seconds),'--reserve-gib','6','--cores','4','--interactive-archive','--benchmark-case',str(index)]
 with (ROOT/'reports'/f'benchmark-launch-{index:02d}.stdout').open('x') as out,(ROOT/'reports'/f'benchmark-launch-{index:02d}.stderr').open('x') as err:
  completed=subprocess.run(command,stdout=out,stderr=err,timeout=seconds+300)
 if completed.returncode:raise RuntimeError('Frozen case failed; preserve all results and stop without replacement: '+str(index))
 registration=read(ROOT/'reports'/f'benchmark-registration-{index:02d}.json')
 validate_complete(read(ROOT/'reports'/('job-'+registration['run_case'])/'stdout.json'),item['arm'],item['variant'])
 print(json.dumps({'completed_logical_index':index,'arm':item['arm'],'variant':item['variant'],'run_case':registration['run_case'],'whole_batch_wall_seconds':time.monotonic()-started}),flush=True)
with (ROOT/'reports/FROZEN_BATCH_TERMINAL.json').open('x') as f:json.dump({'complete':True,'wall_seconds':time.monotonic()-started,'cases':8,'science_credit':0},f,indent=2)
