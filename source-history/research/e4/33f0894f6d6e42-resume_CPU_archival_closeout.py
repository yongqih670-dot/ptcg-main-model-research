"""Only new bounded CPU archival jobs; no GPU/replacement and no old rewrites."""
import ast,datetime,importlib.util,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,read_job_report,save_new,sha,PROJECT,check_sources
from accounting import availability
def main():
 assert not (PROJECT/'research/autonomy/job.lock').exists()
 check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
 if availability(planning_api_version=4)['CPU']*3600<7300:raise RuntimeError('Protect CPU-only complete closure and final reserve')
 prewrite=ROOT/'reports/job-framework-v10-20261108T072813Z-d798d13130/PRE_WRITE_REJECTION_TERMINAL_RECONCILIATION.json'
 assert read(prewrite)['server_case_root_absent']
 targets=[]
 for folder in sorted((ROOT/'reports').glob('job-*')):
  if not (folder/'REQUEST.json').exists() or read(folder/'REQUEST.json')['worker']=='archive_case_worker.py':continue
  report=read_job_report(folder);assert report['terminal']['MainPID']=='0' and not report['terminal']['ControlGroup']
  targets.append({'case':report['ticket']['case'],'manifest_sha256':report['ticket']['manifest_sha256'],'report_sha256':sha(folder/'stdout.json')})
 assert len(targets)==2
 save_new(ROOT/'reports/REPAIRED_CPU_ARCHIVE_FIXED_TARGETS.json',{'scope':'Original CPU fixture and original failed GPU case only; no measurement restart','targets':targets,'old_prewrite_failure_preserved':True,'CPU_whole_seconds_max':1800,'deadline_extension_seconds':0,'science_credit':0})
 for index,item in enumerate(targets):
  print(json.dumps({'phase':'CPU_ONLY_ORIGINALS','source_case':item['case']}),flush=True)
  before=set((ROOT/'reports').glob('job-*'))
  with (ROOT/'reports'/f'repaired-archive-{index:02d}.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports'/f'repaired-archive-{index:02d}.stderr').open('x',encoding='utf-8') as err:
   result=subprocess.run([sys.executable,'-B',str(ROOT/'reports/CPU_ARCHIVAL_REPAIR/entry.py'),'archive_case_worker.py','--kind','CPU','--seconds','1800','--reserve-gib','1','--cores','1','--interactive-archive','--archive-case',item['case']],stdout=out,stderr=err,timeout=1850)
  fresh=set((ROOT/'reports').glob('job-*'))-before
  if result.returncode or len(fresh)!=1:raise RuntimeError('Preserve new bounded CPU archive error; no automatic retries')
  archive=fresh.pop();began=time.monotonic()
  try:
   from archive_catalog import materialize
   proof=materialize(archive)
   save_new(ROOT/'reports'/f'REPAIRED_ORIGINALS_PASS-{index:02d}.json',proof)
  finally:save_new(ROOT/'reports'/f'preparation-repaired-inverse-{index:02d}.json',{'aggregation_id':'framework-v10-repaired-inverse-'+str(index),'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 # Only positively proven no-root/no-unit pre-write rejections are omitted
 # from archival-unit metadata collection. The authoritative remote census
 # and final verifier still reject any real unaccounted server root.
 source=(ROOT/'seal_archive_metadata.py').read_text(encoding='utf-8')
 anchor="  if not (folder/'REQUEST.json').exists() or read(folder/'REQUEST.json')['worker']!='archive_case_worker.py':continue"
 extra="""
  absent=folder/'PRE_WRITE_REJECTION_TERMINAL_RECONCILIATION.json'
  if absent.exists():
   a=read(absent)
   if not a['server_case_root_absent'] or not a['owned_cgroup_absent'] or a['case']!=folder.name.removeprefix('job-'):raise ValueError('Unproven pre-write archival omission')
   continue"""
 assert source.count(anchor)==1;source=source.replace(anchor,anchor+extra)
 adapter=ROOT/'reports/seal_actual_archival_metadata.py'
 adapter.write_text("import pathlib,sys\nROOT=pathlib.Path(__file__).resolve().parents[1]\nsys.path.insert(0,str(ROOT))\nsource="+repr(source)+"\nexec(compile(source,str(ROOT/'seal_archive_metadata.py'),'exec'),{'__file__':str(ROOT/'seal_archive_metadata.py'),'__name__':'__main__'})\n",encoding='utf-8')
 for name,script in [('metadata','reports/seal_actual_archival_metadata.py'),('independent-originals','finalize_archives.py')]:
  began=time.monotonic();print(json.dumps({'phase':name}),flush=True)
  try:
   with (ROOT/'reports'/('repaired-close-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('repaired-close-'+name+'.stderr')).open('x',encoding='utf-8') as err:
    result=subprocess.run([sys.executable,'-B',str(ROOT/script)],stdout=out,stderr=err,timeout=1800)
  finally:save_new(ROOT/'reports'/('preparation-repaired-close-'+name+'.json'),{'aggregation_id':'framework-v10-repaired-close-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
  if result.returncode:raise RuntimeError('Preserve metadata/inverse failure: '+name)
 # Bound recovery administration once, excluding every child/support receipt
 # within this recovery interval. Earlier frozen-start preparation is excluded.
 stopped=read(ROOT/'reports/VERIFIED_FRAMEWORK_PROGRESS.json')['at'];start=datetime.datetime.fromisoformat(stopped).timestamp();end=time.time()
 separately=0.
 for p in list((ROOT/'reports').glob('preparation-*.json'))+list((ROOT/'reports').glob('job-*/receipt.json')):
  if p.stat().st_ctime>=start and read(p)['kind']=='CPU':separately+=read(p)['charged_seconds']
 save_new(ROOT/'reports/preparation-recovery-administration.json',{'aggregation_id':'framework-v10-recovery-administration','kind':'CPU','charged_seconds':max(0,end-start-separately),'method':'Conservative recovery wall minus separately billed CPU jobs/support; excludes earlier active GPU/start preparation.','interval_start_unix':start,'interval_end_unix':end,'separately_billed_seconds_excluded':separately,'science_credit':0})
 # Execute the original final archival/trace/cost audit statements only.
 path=ROOT/'reports/close_invalid_RSS_round.py';spec=importlib.util.spec_from_file_location('invalid_RSS_original_closer',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 case='framework-v10-20261108T070512Z-e4140db510';folder=ROOT/'reports'/('job-'+case)
 module.__dict__.update(case=case,folder=folder,trace=read_job_report(folder)['shared_GPU_load'])
 function=next(x for x in ast.parse(path.read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name=='main')
 start_node=next(i for i,x in enumerate(function.body) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='archive' for t in x.targets))
 exec(compile(ast.Module(body=function.body[start_node:],type_ignores=[]),str(path),'exec'),module.__dict__)
if __name__=='__main__':main()
