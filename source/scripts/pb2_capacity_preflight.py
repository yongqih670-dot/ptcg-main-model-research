"""Read-only admission before registering another PB2 remote raw."""
from pathlib import Path
import argparse,inspect,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    cp=a.config.resolve();out=a.output.resolve()
    if not cp.is_relative_to(ROOT) or not out.is_relative_to(ROOT) or out.exists():raise ValueError('Existing config and new workspace receipt only')
    sp=ROOT/'research/autonomy/state.json';state=read_json(sp);policy=read_json(ROOT/'research/autonomy/policy.json');ph=state['forward_phases']['PB2'];config=read_json(cp)
    if state.get('active_job') or state.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():raise ValueError('Idle sole controller only')
    from ptcg_lab.pb2_scope import validate_stage,SERVER_PHASE_HARD_BYTES
    from ptcg_lab.pb2_framework import validate_manifest_local
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote
    validate_stage(ROOT,config,policy,state,config['PB2_role']!='engineering',False)
    validate_no_unreconciled_remote(ROOT,state);validate_manifest_local(ROOT,config)
    cpu_left=min((ph['CPU_hours_max']-state['budget_used']['cpu_job_wall_hours']+ph['baseline_budget_used']['cpu_job_wall_hours'])*3600,
        (policy['budget']['cpu_job_wall_hours_max']-12-state['budget_used']['cpu_job_wall_hours'])*3600)
    if cpu_left<120:raise ValueError('Protected CPU remainder cannot fit the bounded read')
    from ptcg_lab.pb2_server import input_objects,missing_cached_input_uploads
    originals,_,_,_=input_objects(ROOT,ROOT,config)
    fork=config.get('PB2_fork_input')
    if fork:
        path=ROOT/fork['path']
        if sha256(path)!=fork['sha256'] or path.stat().st_size!=fork['bytes']:raise ValueError('Original complete CPU fork changed')
        originals[fork['sha256']]=path
    files=[{'sha256':digest,'bytes':path.stat().st_size} for digest,path in originals.items()]
    if config.get('PB2_input_capsule'):files=missing_cached_input_uploads(ROOT,files,config['PB2_input_capsule'])
    upload=sum(row['bytes'] for row in files);expansion=0
    if files and config.get('PB2_input_bundle_delivery'):
        from ptcg_lab.pb2_scope import reference
        spec=reference(ROOT,config['PB2_input_bundle_delivery'])['spec']
        upload=sum(row['bytes'] for row in spec['shards']);expansion=sum(row['bytes'] for row in spec['original_files'])
    growth=upload+expansion+config['reserved_future_bytes']
    from ptcg_lab.server_workspace import logical_bytes
    remote="import os,json,shutil,signal,subprocess,time\nfrom pathlib import Path\nsignal.alarm(45)\n"+inspect.getsource(logical_bytes)+r'''
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3');retained=[Path('/srv/storage1/project_user/ptcg-hybrid-v3'),Path('/srv/storage2/project_user/ptcg-hybrid-v3')]
for folder in [root,*retained]:
 assert folder.resolve()==folder and not folder.is_symlink() and folder.stat().st_uid==os.getuid()==1005 and folder.stat().st_mode&0o077==0
 assert json.loads((folder/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(folder)}
used=logical_bytes(root)+sum(logical_bytes(folder) for folder in retained)+256*2**20
unit=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-trial-*'],text=True,capture_output=True,timeout=10,check=True)
live=unit.stdout.splitlines();free=shutil.disk_usage(root).free
print(json.dumps({'at_server_unix':time.time(),'workspace_bytes_with256MiB_headroom':used,'physical_free_bytes':free,
    'future_upload_and_reserved_growth_bytes':GROWTH,'phase_hard_max_bytes':CEILING,'minimum_free_reserve_bytes':20*2**30,
    'can_start':not live and used+GROWTH<=CEILING and free-GROWTH>=20*2**30,
    'live_owned_project_services':live,'read_only_no_server_mutation':True,'no_lease_ticket_upload_or_raw_registered':True,
    'mountinfo':[line for line in Path('/proc/self/mountinfo').read_text().splitlines() if '/srv/storage4 ' in line]}))
'''
    remote=remote.replace('GROWTH',str(growth)).replace('CEILING',str(SERVER_PHASE_HARD_BYTES))
    queries=[]
    for query in range(2):
        try:
            response=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=55)
        except subprocess.TimeoutExpired:
            response=subprocess.CompletedProcess([],1,'','Read-only capacity query reached its55s deadline')
        queries.append({'query':query+1,'exit_code':response.returncode,'stderr':response.stderr[-1800:]})
        if not response.returncode:break
    cost=time.monotonic()-began+2
    result={'at':utcnow(),'complete':response.returncode==0,'source_config':ref(cp),'CPU_seconds':cost,
        'script_sha256':sha256(__file__),'prospective_upload_bytes':upload,'reserved_growth_bytes':config['reserved_future_bytes'],
        'all_original_failed_raws_and_costs_preserved':True,'new_raw':0,'bounded_readonly_queries':queries}
    if response.returncode:result.update(can_start=False,error=response.stderr[-1800:])
    else:result.update(json.loads(response.stdout))
    atomic_json(out,result)
    state=read_json(sp);ph=state['forward_phases']['PB2'];state['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['support_CPU_receipts'].append(ref(out));ph['latest_readonly_capacity_preflight']=ref(out)
    if result['can_start']:ph['resource_wait']=None
    else:
        ph['resource_wait']={'at':utcnow(),'no_active_job_or_service':not result.get('live_owned_project_services'),
            'actual_capacity_evidence':ref(out),'required_free_bytes':growth+20*2**30,'new_raw_during_wait':0}
    state.update(updated_at=utcnow(),last_completed_action='Read-only capacity preflight '+('passed' if result['can_start'] else 'held')+'; no new raw or lease issued')
    atomic_json(sp,state);lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB2=ph,budget_snapshot=state['budget_used'],active_run_id=None,active_job_identity=None,
        next_action=('Capacity passed for exactly the bound source_config; continue its original latest full positive state when present, never restart a parent or zero fork after positive updates.' if result['can_start'] else 'Capacity held before raw registration; preserve the bound source_config and latest original state. No raw or capacity limit changed.'))
    atomic_json(lp,latest)
    print({'preflight':ref(out),'can_start':result['can_start'],'current_free_GiB':result.get('physical_free_bytes',0)/2**30,
        'required_free_GiB':(growth+20*2**30)/2**30,'new_raw':0,'CPU_seconds':cost})
    if response.returncode:raise SystemExit(1)
if __name__=='__main__':main()
