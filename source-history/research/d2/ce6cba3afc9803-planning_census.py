"""Read-only capacity forecast; it grants no storage or GPU admission."""
import ast,datetime,json,math,os,pathlib,shlex,subprocess,sys,time
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT,read_job_report

def main():
    began=time.monotonic()
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    old=ROOT.parent/'v8_20261108_idle_GPU4'
    tree=ast.parse((old/'admission.py').read_bytes())
    code=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='CODE' for x in n.targets))
    # Planning reports both sides of the old bound; it does not relax one.
    code=code.replace("assert sum(sizes)+growth<=240*2**30 and free-growth>=20*2**30", "assert free>=20*2**30")
    cpu_source_sizes=[]
    for f in (ROOT/'reports').glob('job-*'):
        if not (f/'REQUEST.json').exists() or read(f/'REQUEST.json')['worker']!='archive_case_worker.py':continue
        report=read_job_report(f);s=report.get('summary',{})
        if s.get('status')=='PASS':cpu_source_sizes.append(s['all_original_bytes'])
    assert len(cpu_source_sizes)>=2
    failed_B_original_bytes=read(old/'reports/job-framework-v8-20261108T051030Z-421aeebaf0/stdout.json')['summary']['all_original_bytes']
    per_case_upper=failed_B_original_bytes+max(cpu_source_sizes)
    growth=math.ceil(1.3*4*per_case_upper)+2**30
    local=0;walk=pathlib.Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
    for current,dirs,names in os.walk(walk,followlinks=False):
        for name in dirs+names:
            path=pathlib.Path(current)/name
            try:
                st=path.lstat()
                if path.is_symlink() or not path.is_dir():local+=st.st_size
            except FileNotFoundError:pass
    expected=next(x for x in read(old/'PERFORMANCE_PROTOCOL.json')['environment']['GPU_driver_rows'] if x.startswith('4,'))
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
    try:
        result=subprocess.run(cmd,input=json.dumps({'forecast_bytes':growth,'expected_GPU4_row':expected})+'\n',capture_output=True,text=True,timeout=190)
        if result.returncode:raise RuntimeError(result.stderr[-2000:])
        server=json.loads(result.stdout)
        row={'status':'READ_ONLY_PLANNING_CENSUS_NOT_ADMISSION','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
             'local':{'logical_bytes':local,'physical_free_bytes':psutil.disk_usage(str(PROJECT)).free,'available_RAM_bytes':psutil.virtual_memory().available},
             'server':server,'complete_B4_growth_upper_bound_bytes':growth,
             'growth_basis':{'old_failed_B_all_original_logical_bytes':failed_B_original_bytes,'additional_full_CPU_tail_all_original_logical_bytes_upper_bound':max(cpu_source_sizes),'four_cases':4,'factor':1.3,'closure_reserve_bytes':2**30,'intentional_overlap_conservatively_not_subtracted':True},
             'local_projected_GiB':(local+growth)/2**30,'server_projected_GiB':(server['total_logical_bytes']+growth)/2**30,
             'old_240GiB_local_fits':local+growth<=240*2**30,'old_240GiB_server_fits':server['total_logical_bytes']+growth<=240*2**30,
             'prospective_256GiB_server_would_fit':server['total_logical_bytes']+growth<=256*2**30,
             'GPU_job_started':False,'storage_bound_changed':False,'science_credit':0}
        save_new(ROOT/'reports/PLANNING_CENSUS.json',row);print(json.dumps(row))
    finally:
        save_new(ROOT/'reports/preparation-planning-census.json',{'aggregation_id':'framework-v9-planning-census','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
