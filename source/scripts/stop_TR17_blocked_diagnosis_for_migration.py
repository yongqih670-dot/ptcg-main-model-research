"""Stop only the exact zero-update diagnostic waiting on GPU capacity."""
import json,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
RID='20261105T062918Z_tr17-b-numerical-diagnosis-002_034460'
run=root/'runs'/RID;config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
state=read_json(root/'research/autonomy/state.json')
if state.get('active_run_id')!=RID or config.get('engineering_only') is not True or config.get('TR17_engineering_case')!='parity_diagnosis':
 raise ValueError('Exact active zero-update diagnostic only')
script="""import json,os,sys,time
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Exact owned job required')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
from ptcg_lab.io import read_json,atomic_json,utcnow
props=systemd_job.inspect_service(IDENTITY['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=IDENTITY or systemd_job.terminal(props):raise ValueError('Exact active unit differs')
ticket=read_json(p/'ticket.json');manifest=read_json(p/'training-manifest.json')
if ticket['lease_epoch']!=EPOCH or not manifest['engineering_only'] or manifest['TR17_engineering_case']!='parity_diagnosis':raise ValueError('Engineering role changed')
if any((p/name).exists() for name in ['TR17-numerical-parity-diagnosis-progress.json','TR17-numerical-parity-diagnosis.json','latest-exact-GPU-restore.json']):raise ValueError('Diagnosis already began; inspect before migration')
capacity=read_json(p/'resource-training-control.json');resources=read_json(p/'resources.json')
if capacity['command']!='pause' or resources['gpu']['own_service_process_gpu_memory_mib']!=0:raise ValueError('Not a zero-GPU capacity-blocked diagnostic')
path=p/'manual-training-control.json'
if path.exists():raise ValueError('Do not overwrite an existing manual request')
request={'at':utcnow(),'run_id':RUN,'lease_epoch':EPOCH,'sequence':0,'command':'stop',
 'reason':'Migrate this zero-update diagnostic from capacity-blocked GPU7 to a currently available authorized GPU; preserve all source data, costs and waiting evidence.'}
atomic_json(path,request)
print(json.dumps({'at':utcnow(),'original_identity':IDENTITY,'request':request,'original_scientific_data_changed':False,'other_processes_signaled':False}))
""".replace('RUN',repr(RID)).replace('IDENTITY',repr(lease['identity'])).replace('EPOCH',repr(lease['lease_epoch']))
r=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=30)
if r.returncode:raise RuntimeError(r.stderr[:2000])
dest=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104/science-b001-recovery-20261105'
atomic_json(dest/'BLOCKED_DIAGNOSIS_MIGRATION_STOP_REQUEST.json',json.loads(r.stdout))
print(r.stdout)
