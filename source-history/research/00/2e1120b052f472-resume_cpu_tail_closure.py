"""Continue only the uncompleted local verification/planning stages."""
import ast,importlib.util,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,save_new,sha,PROJECT
from accounting import availability
def main():
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    assert read(ROOT/'reports/ARCHIVE_METADATA_CLOSURE.json')['complete']
    assert read(ROOT/'reports/VERIFIED_FRAMEWORK_PROGRESS-source-archive-0.json')['phase']=='CURRENT_ORIGINAL_SOURCE_ARCHIVAL_QUEUE_COMPLETE'
    assert not (ROOT/'reports/FINAL_ARCHIVE.json').exists()
    assert availability(planning_api_version=4)['CPU']*3600>2400
    for name,script,bound,self_bills in [
        ('independent-originals-path-fixed','reports/finalize_v9_scope.py',1850,False),
        ('planning-census','reports/planning_census.py',400,True),
        ('acceptance-matrix','reports/update_acceptance_matrix.py',30,True),
        ('reviewable-forward-scope','reports/prepare_reviewable_forward_scope.py',30,True)]:
        began=time.monotonic();print(json.dumps({'stage':name,'CPU_only':True}),flush=True)
        try:
            with (ROOT/'reports'/('resumed-close-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('resumed-close-'+name+'.stderr')).open('x',encoding='utf-8') as err:
                result=subprocess.run([sys.executable,'-B',str(ROOT/script)],stdout=out,stderr=err,timeout=bound)
        finally:
            if not self_bills:save_new(ROOT/'reports'/('preparation-resumed-'+name+'.json'),{'aggregation_id':'framework-v9-resumed-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
        if result.returncode:raise RuntimeError('Preserve failed stage; no completed-stage rerun: '+name)
    # Execute the original final audit/seal statements without replaying any
    # original proof creation, metadata call or archival case.
    path=ROOT/'reports/close_cpu_tail_repair.py'
    spec=importlib.util.spec_from_file_location('original_close_cpu_tail',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    function=next(x for x in ast.parse(path.read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name=='main')
    start=next(i for i,x in enumerate(function.body) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='archive' for t in x.targets))
    tail=ast.Module(body=function.body[start:],type_ignores=[])
    exec(compile(tail,str(path),'exec'),module.__dict__)
if __name__=='__main__':main()
