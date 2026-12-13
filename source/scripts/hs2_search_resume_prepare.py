"""Audit closed originals and register exact fixed-panel continuation."""
from pathlib import Path
import datetime,json,math,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.hs2_prediction_sequence import state,save,ref
from pb2_remote_transport import bounded_rpc,render
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'
FOLDER=BASE/'search-recovery-20261118'

def main():
    s,h=state();assert not s['active_run_id'] and not s['active_job'] and not h['finite_prediction_sequence'] and not (ROOT/'research/autonomy/job.lock').exists()
    accepted=read_json(FOLDER/'CPU_RECOVERY_ACCEPTED.json');assert accepted['accepted'] and sha256(ROOT/'ptcg_lab/evaluate.py')==accepted['fixed_evaluate_sha256']
    ids=['20261117T123047Z_hs2-search_native_2fca3f','20261117T155341Z_hs2-search_native_22066f'];handles={rid:read_json(ROOT/'runs'/rid/'remote-job.json') for rid in ids}
    relative='research/autonomy/activations/HS2-scale-prediction-20261116/search/native-S1/series.jsonl'
    snapshot=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),render('''import pathlib,json,hashlib,subprocess,os,fcntl
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
lock=(root/'.HS2-controller-execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
out={}
for rid,h in HANDLES.items():
 q=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','MainPID','-p','ControlGroup','-p','Result','-p','ExecMainStatus'],capture_output=True,text=True,check=True,timeout=10)
 d=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x);assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic'] and d['MainPID']=='0' and d['SubState'] in ('exited','failed','dead')
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not d['ControlGroup'] or not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
 p=root/'jobs'/rid/'control'/REL;raw=p.read_bytes();rows=[json.loads(x) for x in raw.splitlines()];assert len(rows)==402 and hashlib.sha256(raw).hexdigest()==SHA
 out[rid]={'properties':d,'empty_cgroup':True,'original_journal_sha256':hashlib.sha256(raw).hexdigest(),'complete_BO3':len(rows),'new_BO3_in_failed_resume':0 if rid.endswith('22066f') else None}
print(json.dumps(out))
''',HANDLES=handles,REL=relative,SHA=accepted['original_series_sha256']),FOLDER,time.time()+1800,70,True)
    atomic_json(FOLDER/'ORIGINAL_SERVER_TERMINALS_AND_402_VERIFIED.json',{'at':utcnow(),'runs':snapshot,'sole_local_finite10748_absent':not __import__('psutil').pid_exists(10748)})
    old=read_json(BASE/'post-prediction-return-002/FROZEN_PROGRAM.json');sources=[]
    for binding in old['sources']:
        if binding['path']=='scripts/hs2_post_prediction_continue_002.py':continue
        assert sha256(ROOT/binding['path'])==binding['sha256'];sources.append(binding)
    sources.extend([ref(ROOT/'ptcg_lab/evaluate.py'),ref(ROOT/'scripts/hs2_search_resume.py')])
    for binding in (h['search_template'],h['search_schedule'],h['search_actual_acceptance'],h['prediction_selection'],h['prediction_test_result']):assert sha256(ROOT/binding['path'])==binding['sha256']
    cfg=h['evaluation_job_configurations']['search_native'];journal=ROOT/cfg['output_folder']/'series.jsonl';rows=[json.loads(x) for x in journal.read_bytes().splitlines()]
    transfer=read_json(ROOT/'runs'/ids[0]/'RESUMED_TRANSFER.json');throughput=transfer['bytes']/transfer['seconds'];mean=sum(r['seconds'] for r in rows)/len(rows)
    program={'at':utcnow(),'authority':h['authority'],'controller_thread_id':s['controller_thread_id'],'deadline_unix':old['deadline_unix'],'sources':sources,'repair':ref(FOLDER/'CPU_RECOVERY_ACCEPTED.json'),'server_terminals':ref(FOLDER/'ORIGINAL_SERVER_TERMINALS_AND_402_VERIFIED.json'),
        'search_schedule':h['search_schedule'],'search_template':h['search_template'],'search_acceptance':h['search_actual_acceptance'],'original_402_series':ref(journal),'original_successful_source_run_id':ids[0],'failed_resume_run_id':ids[1],
        'measured_BO3_seconds':mean,'measured_return_bytes_per_second':throughput,'archive_bytes_per_BO3_conservative':math.ceil(2*transfer['bytes']/402),'measured_cumulative_402_archive':ref(ROOT/'runs'/ids[0]/'RESUMED_TRANSFER.json'),
        'route':'Exact original402 -> S1 remaining8 -> frozen410 S2 -> original1230BO3 comparison/report/stop','no_reprofile_retrain_refreeze_or_resample_completed_slots':True,'all_old_costs_attempts_deadlines_and_final_reserves_retained':True}
    path=FOLDER/'FROZEN_PROGRAM.json';assert not path.exists();atomic_json(path,program)
    began=datetime.datetime.fromisoformat(read_json(FOLDER/'REGISTERED.json')['at']).timestamp();seconds=time.time()-began;cost=FOLDER/'CONTROL_REPAIR_ACCOUNTING.json';atomic_json(cost,{'at':utcnow(),'CPU_seconds_conservative_control_wall':seconds,'includes_failed_Windows_fixture_attempt_and_successful_real402_checks':True,'no_scientific_game_model_or_environment_updates':True});h['CPU_seconds_charged']+=seconds;s['budget_used']['cpu_job_wall_hours']+=seconds/3600;h['support_costs'].append(ref(cost));h['search_resume_program']=ref(path);h['managed_finite_terminal']=None;save(s)
    print(json.dumps({'program':ref(path),'mean_BO3_seconds':mean,'return_bytes_per_second':throughput,'CPU_support_seconds':seconds}),flush=True)

if __name__=='__main__':main()
