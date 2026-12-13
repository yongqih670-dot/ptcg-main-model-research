"""Merge the closed delegate once, after complete real local archival."""
from pathlib import Path
import copy,datetime,json,os,shutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from hs2_offline_return import RETURN,FOLDER,WINDOW,BASE,rpc
from pb2_remote_transport import render
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    assert not (RETURN/'PRINCIPAL_CONTROL_RECLAIMED.json').exists(),'Reclaim and budget merge are one-time only'
    complete=read_json(RETURN/'LOCAL_ARCHIVE_COMPLETE.json');assert complete['all_mapped_files_verified']>5000
    snap=read_json(RETURN/'SERVER_SNAPSHOT.json');assert snap['released']['native_active_run_id'] is None
    remote=read_json(RETURN/'server-control/research/autonomy/state.json');policy=read_json(RETURN/'server-control/research/autonomy/policy.json')
    s=read_json(ROOT/'research/autonomy/state.json');local=copy.deepcopy(s);h=remote['forward_phases']['HS2'];old=s['forward_phases']['HS2']
    assert s['controller_thread_id']==remote['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert s['active_run_id']==Path(WINDOW).name and not remote['active_run_id'] and not remote['active_job']
    lock=ROOT/'research/autonomy/job.lock';assert read_json(lock)['run_id']==Path(WINDOW).name
    manifest=read_json(RETURN/'REMOTE_FILE_MANIFEST.json')
    for key in ('state.json','policy.json','latest-continuation.json'):
        path=ROOT/'research/autonomy'/key;backup=RETURN/'before-reclaim'/key;backup.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,backup)
    # Verify every original server-only receipt against its exact locally
    # returned PT and ZIP. These are actual return-time checks, never old ACKs.
    import torch
    receipts=[];last_states=[]
    for item in h['offline_run_manifest']:
        rid=item['run_id'];run=ROOT/'runs'/rid
        if item['compute_kind']!='gpu':continue
        folders=run/'offline-server';points=sorted((folders/'prediction-server-receipts').glob('*.json'))
        assert len(points)>=2 and not list((folders/'prediction-acks').glob('*.json'))
        for p in points:
            value=read_json(p);assert value['schema']=='HS2_SERVER_DURABLE_OFFLINE_v1' and value['local_archive_pending'] and not value['local_ACK_created']
            bundle=value['checkpoint_bundle'];pt=folders/'prediction-checkpoints'/f"{bundle['generation']:06}.pt";z=pt.with_suffix('.zip')
            assert sha256(pt)==value['full_state_sha256']==bundle['descriptor']['checkpoint_sha256'] and sha256(z)==bundle['sha256']
            receipts.append({'receipt':ref(p),'generation':bundle['generation'],'state':ref(pt),'package':ref(z)})
        for p in points[-2:]:
            value=read_json(p);pt=folders/'prediction-checkpoints'/f"{value['checkpoint_bundle']['generation']:06}.pt"
            full=torch.load(pt,map_location='cpu',weights_only=False);st=full['state'];assert not st['engineering_only'] and st['variant']=='small'
            assert st['optimizer_steps']==st['epoch']*12525+st['cursor'] and min(st['hand_gradient_BO3'],st['value_gradient_BO3'])==12525
            last_states.append({'generation':value['checkpoint_bundle']['generation'],'optimizer_steps':st['optimizer_steps'],'epoch':st['epoch'],'cursor':st['cursor'],'full_state_keys':list(full)})
        assert last_states[-1]['optimizer_steps']==62625
    atomic_json(RETURN/'ALL_SERVER_POINTS_LOCALLY_VERIFIED.json',{'at':utcnow(),'points':receipts,'two_latest_complete_states':last_states,'original_server_only_durability_mode_preserved':True})
    terminal=rpc(render('''import pathlib,json,subprocess,fcntl,os
w=pathlib.Path(WINDOW);release=json.loads((w/'RELEASED.json').read_text());assert release['native_active_run_id'] is None
s=json.loads((w/'control/research/autonomy/state.json').read_text());assert not s['active_run_id'] and not s['active_job']
lock=(w.parents[1]/'.HS2-controller-execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
units={}
for name,expected in UNITS.items():
 q=subprocess.run(['systemctl','--user','show',name,'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ExecMainExitTimestampMonotonic','-p','ActiveState','-p','SubState','-p','MainPID','-p','ControlGroup'],text=True,capture_output=True,check=True,timeout=10)
 d=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x);assert d['InvocationID']==expected['InvocationID'] and d['ExecMainStartTimestampMonotonic']==expected['ExecMainStartTimestampMonotonic'] and d['MainPID']=='0' and d['SubState'] in ('exited','dead','failed')
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not d['ControlGroup'] or not cg.exists() or not (cg/'cgroup.procs').read_text().strip();units[name]=d
receipt={'at':AT,'principal_thread_id':s['controller_thread_id'],'local_archive':ARCHIVE,'points_verified':POINTS,'offline_lease_closed_for_future_dispatch':True,'original_server_receipts_and_data_retained':True,'exact_terminal_units':units}
p=w/'POST_OFFLINE_LOCAL_ARCHIVE_AND_RETURN.json';assert not p.exists()
with p.open('x') as f:json.dump(receipt,f,indent=2);f.flush();os.fsync(f.fileno())
fd=os.open(str(w),os.O_DIRECTORY);os.fsync(fd);os.close(fd)
print(json.dumps(receipt))
''',WINDOW=WINDOW,UNITS={k:v.get('actual',v) for k,v in snap['controller_and_workers'].items()},AT=utcnow(),ARCHIVE=ref(RETURN/'LOCAL_ARCHIVE_COMPLETE.json'),POINTS=ref(RETURN/'ALL_SERVER_POINTS_LOCALLY_VERIFIED.json')),75,False)
    atomic_json(RETURN/'SERVER_RETURN_ACK.json',terminal)
    raw_seconds=sum(read_json(ROOT/'runs'/x['run_id']/'attempts.json')[0]['seconds'] for x in h['offline_run_manifest'])
    manager=terminal['exact_terminal_units'][snap['lease']['controller_unit']]
    span=(int(manager['ExecMainExitTimestampMonotonic'])-int(manager['ExecMainStartTimestampMonotonic']))/1e6
    thin=max(0.,span-raw_seconds)
    shadow=read_json(FOLDER/'LOCAL_AFTER_ACTIVATION_CONTROL_COST.json')['CPU_seconds']
    # Include initial uninstrumented read/preparation conservatively, then all
    # measured local wall time through full reconciliation. No offline idle fee.
    return_start=Path(ROOT/'scripts/hs2_offline_return.py').stat().st_ctime-120
    support=time.time()-return_start;assert support>0
    cpu=shadow+thin+support
    remote['budget_used']['cpu_job_wall_hours']+=cpu/3600;h['CPU_seconds_charged']+=cpu
    added_roots=[RETURN,BASE/'blind-test-800',BASE/'prediction/small',BASE/'offline-finite',*(ROOT/'runs'/x['run_id'] for x in h['offline_run_manifest'])]
    added_bytes=sum(p.stat().st_size for root in added_roots for p in root.rglob('*') if p.is_file())
    remote['budget_used']['new_workspace_artifacts_gib']=max(remote['budget_used']['new_workspace_artifacts_gib'],local['budget_used']['new_workspace_artifacts_gib'])+added_bytes/2**30
    assert remote['budget_used']['new_workspace_artifacts_gib']<policy['budget']['new_workspace_artifacts_gib_max']
    assert shutil.disk_usage(ROOT).free>=20*2**30
    assert remote['budget_used']['gpu_job_wall_hours']>=local['budget_used']['gpu_job_wall_hours']
    assert remote['budget_used']['cpu_job_wall_hours']>=local['budget_used']['cpu_job_wall_hours']
    assert remote['budget_used']['executed_research_experiments']==local['budget_used']['executed_research_experiments']+2
    accounting={'at':utcnow(),'server_raw_seconds':raw_seconds,'server_controller_span_seconds':span,'thin_controller_CPU_seconds_not_in_raws':thin,'local_after_activation_shadow_CPU_seconds_added_once':shadow,
        'return_control_and_archive_CPU_seconds_conservative_wall':support,'return_start_unix':return_start,'includes120s_conservative_initial_read_reserve':True,'total_additional_CPU_seconds':cpu,
        'local_before_budget':local['budget_used'],'closed_server_budget_before_extra_support':read_json(RETURN/'server-control/research/autonomy/state.json')['budget_used'],'merged_budget':remote['budget_used'],'failed_test_cost_and_all_original_attempts_preserved':True,
        'local_additional_artifact_bytes_conservative':added_bytes,'small_old_partial_output_and_repeated_historical_bytes_conservatively_included':True,'local_free_bytes':shutil.disk_usage(ROOT).free}
    atomic_json(RETURN/'RETURN_ACCOUNTING.json',accounting)
    h.setdefault('support_costs',[]).append(ref(RETURN/'RETURN_ACCOUNTING.json'))
    for binding in old.get('support_costs',[]):
        if binding not in h['support_costs']:h['support_costs'].append(binding)
    sequence=h['finite_prediction_sequence'];h.setdefault('closed_finite_prediction_sequences',[]).append({**sequence,'result':'closed_offline_delegate_'+snap['released']['outcome'],'terminal_and_archive_return':ref(RETURN/'SERVER_RETURN_ACK.json')})
    h['finite_prediction_sequence']=None;h['managed_finite_terminal']=None
    handover=copy.deepcopy(old['offline_handover']);handover.update(status='returned_to_original_principal',returned_at=utcnow(),archive_complete=ref(RETURN/'LOCAL_ARCHIVE_COMPLETE.json'),server_return=ref(RETURN/'SERVER_RETURN_ACK.json'),accounting=ref(RETURN/'RETURN_ACCOUNTING.json'),computer_shutdown_ready=False)
    h.update(offline_handover=handover,offline_local_archive_pending=False,next_action='Finalize original800 complete journal report after deck-strata metadata repair; retain failed raw and all fees, then original gated new-model timing and fixed S1/S2')
    for item in h['offline_run_manifest']:item['local_archive_pending']=False;item['post_offline_local_archive']=ref(RETURN/'LOCAL_ARCHIVE_COMPLETE.json')
    for model in h['models'].values():
        for key in ('model','complete_selected_state','metrics'):assert sha256(ROOT/model[key]['path'])==model[key]['sha256']
    assert remote['budget_used']['cpu_job_wall_hours']<policy['budget']['cpu_job_wall_hours_max']-12 and h['CPU_seconds_charged']<h['CPU_hours_max']*3600
    remote.update(active_run_id=None,active_job=None,updated_at=utcnow(),next_action=h['next_action'])
    atomic_json(ROOT/'research/autonomy/policy.json',policy);atomic_json(ROOT/'research/autonomy/state.json',remote)
    latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=remote['current_phase'],HS2=h,active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,budget_snapshot=remote['budget_used'],next_action=h['next_action']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
    assert read_json(lock)['run_id']==Path(WINDOW).name;lock.unlink()
    receipt={'at':utcnow(),'principal_thread_id':remote['controller_thread_id'],'sole_local_dispatch_reclaimed':True,'closed_offline_window_id':Path(WINDOW).name,'local_archive':ref(RETURN/'LOCAL_ARCHIVE_COMPLETE.json'),'server_return':ref(RETURN/'SERVER_RETURN_ACK.json'),'accounting':ref(RETURN/'RETURN_ACCOUNTING.json'),'all_original_failures_fees_source_data_and_paused_Goal_retained':True,'no_live_controller_or_native_worker_overlap':True}
    atomic_json(RETURN/'PRINCIPAL_CONTROL_RECLAIMED.json',receipt);print(json.dumps(receipt),flush=True)

if __name__=='__main__':main()
