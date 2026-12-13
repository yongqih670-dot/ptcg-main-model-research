"""Fresh read-only capacity/resource evidence before the authorized fixed eight."""
import base64,datetime,json,math,os,shlex,subprocess,sys,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,qualification_binding
from accounting import availability
started=time.monotonic()
try:
    if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Another controlled job is active')
    state=read(PROJECT/'research/autonomy/state.json')
    if state.get('active_run_id') or state.get('active_job'):raise RuntimeError('Scientific heavy work is active')
    policy=read(PROJECT/'research/autonomy/policy.json');available=availability(planning_api_version=4)
    if available['GPU']<18 or available['CPU']<4:raise RuntimeError('Measured eight-case bound plus conservative remaining CPU archival planning cannot fit ordinary resources')
    cases=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json')['qualified_cases']
    qualified={a:read(ROOT/'reports'/('job-'+c)/'stdout.json') for a,c in cases.items()}
    forecast=math.ceil(1.3*sum(4*v['summary']['retained_logical_bytes'] for v in qualified.values()))
    closure_reserve=2**30;reserve=forecast+closure_reserve
    def guard():
        if time.monotonic()-started>1700 or psutil.virtual_memory().available<8*2**30 or psutil.Process().memory_info().rss>512*2**20:raise RuntimeError('Finite fresh local admission reserve')
    proc=psutil.Process();proc.cpu_affinity([proc.cpu_affinity()[0]])
    local=0;count=0;census_root=Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
    for directory,dirs,names in os.walk(census_root,followlinks=False):
        for name in dirs+names:
            path=Path(directory)/name
            try:
                if path.is_symlink() or path.is_file():local+=path.lstat().st_size
            except FileNotFoundError:pass
            count+=1
            if count%1000==0:guard()
    guard();free=psutil.disk_usage(str(PROJECT)).free
    if local+reserve>240*2**30 or free-reserve<20*2**30:raise RuntimeError('Fresh local eight-case original-retention forecast exceeds unchanged capacity/free reserve')
    remote=(ROOT/'remote_job.py').read_text(encoding='utf-8');segment=remote[remote.index('if root.is_symlink()'):remote.index("case=root/'engineering'/P['case']")]
    code="""import json,os,pathlib,resource,signal,shutil,subprocess,sys,time
signal.alarm(180);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
connected_at=time.time();P=json.loads(sys.stdin.readline(2**20));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
"""+segment+"""
mount=subprocess.run(['findmnt','-T',str(root),'--json','-o','TARGET,SOURCE,FSTYPE,OPTIONS'],capture_output=True,text=True,timeout=5,check=True)
print(json.dumps({'status':'PASS','project_root':str(root),'uid':os.getuid(),'root_device':root.stat().st_dev,'retained_root_device':retained.stat().st_dev,'capacity_bytes':sizes,'forecast_and_closure_reserved_bytes':reserve,'physical_free_bytes':free,'GPU':gpu,'host_memory':mem,'original_science_service_terminal':props,'mount':json.loads(mount.stdout),'server_files_written':0,'no_GPU_allocated':True}))
"""
    source=ROOT/'reports/FRESH_EIGHT_ADMISSION_SERVER_CODE.py'
    with source.open('x',encoding='utf-8') as stream:stream.write(code)
    packet={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','client_time':time.time(),'files':[],'reserved_bytes':reserve,'kind':'GPU','benchmark_case':0}
    encoded=base64.b64encode(code.encode()).decode();command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote('import base64;exec(base64.b64decode('+repr(encoded)+'))')]
    result=subprocess.run(command,input=json.dumps(packet)+'\n',capture_output=True,text=True,timeout=200)
    with (ROOT/'reports/FRESH_EIGHT_ADMISSION_SERVER.stderr').open('x',encoding='utf-8') as stream:stream.write(result.stderr)
    with (ROOT/'reports/FRESH_EIGHT_ADMISSION_SERVER.stdout').open('x',encoding='utf-8') as stream:stream.write(result.stdout)
    if result.returncode:raise RuntimeError('Fresh server admission failed: '+result.stderr[-2000:])
    server=json.loads(result.stdout);guard()
    if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Another controlled job appeared during read-only admission')
    proof={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'local':{'actual_logical_bytes':local,'physical_free_bytes':free,'RAM_available_bytes':psutil.virtual_memory().available,'forecast_and_closure_reserved_bytes':reserve},'server':server,'eight_case_retention_forecast_bytes':forecast,'additional_original_archival_planning_reserve_bytes':closure_reserve,'ordinary_hours_available':availability(planning_api_version=4),'qualified_execution_bindings':{a:qualification_binding(ROOT/'reports'/('job-'+c)) for a,c in cases.items()},'authority_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),'server_readonly_code_sha256':sha(source),'old_capacity_hard_GiB':240,'physical_free_reserve_GiB':20,'scientific_updates':0,'actual_wall_seconds':time.monotonic()-started}
    save_new(ROOT/'reports/FRESH_EIGHT_ADMISSION.json',proof)
    print(json.dumps(proof))
finally:
    save_new(ROOT/'reports/preparation-fresh-eight-admission.json',{'aggregation_id':'framework-v4-fresh-eight-admission','kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual finite fresh local and read-only server ownership/capacity/free/memory/GPU6/terminal admission; all counts taken after current CPU archive ended. No new controlled GPU registration.','science_credit':0})
