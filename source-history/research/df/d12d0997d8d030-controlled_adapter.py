"""Concrete CLI/receipt adapter for scripts/run_experiment.py. Offline by default.

No use of run_TR17_registered_case: that wrapper writes the closed TR17 case
ledger. No registration, job.lock, ticket creation or network code here.
An execution capability issued by the sole controller is required separately
from this package. Existing entry admission is never bypassed.
"""
import argparse,datetime,hashlib,json,math,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
SCOPE='TR17-framework-candidate-v2-20261106'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def bound(project,ref):
    if not isinstance(ref,dict) or set(ref)!={'path','sha256'}:raise ValueError('Complete path/hash reference required')
    relative=Path(ref['path'])
    if relative.is_absolute() or '..' in relative.parts:raise ValueError('Relative owned reference required')
    path=project/relative
    for part in [path,*path.parents]:
        if part==project.parent:break
        if part.is_symlink() or getattr(part,'is_junction',lambda:False)():raise ValueError('Linked source reference')
    if not path.is_file() or path.stat().st_size>2**20 or sha(path)!=ref['sha256']:raise ValueError('Bounded source/reference changed')
    return path

def plan(request,project=PROJECT):
    if request.get('schema')!=2 or request.get('scope')!=SCOPE:raise ValueError('New adapter request scope required')
    config_path=bound(project,request['config']);config=read(config_path)
    entry=bound(project,request['controlled_entry'])
    if entry!=(project/'scripts/run_experiment.py'):raise ValueError('Only existing controlled experiment entry allowed')
    if config.get('engineering_only') is not True or config.get('new_scientific_training') is not False or config.get('maximum_attempts')!=1:
        raise ValueError('One-attempt isolated engineering config required')
    if config.get('forward_phase')=='TR17' or config.get('TR17_authorization'):
        raise ValueError('Closed TR17 science authority cannot be borrowed; new forward engineering registration required')
    if config.get('framework_v2_acceptance'):
        raise ValueError('Old CPU journal_io/104-decision gate cannot certify this A/B native candidate')
    seconds=request.get('wall_seconds')
    if type(seconds) is not int or not 0<seconds<=86400:raise ValueError('Finite new signed wall limit required')
    label=request.get('label')
    if not isinstance(label,str) or not label.startswith('candidate-') or len(label)>48 or not all(c.isalnum() or c=='-' for c in label):raise ValueError('New immutable engineering case label required')
    command=[request.get('project_python',str(project/'.venv/Scripts/python.exe')),'-B',str(entry),'--config',str(config_path),
             '--label',label,'--wall-seconds',str(seconds),'--hypothesis','Frozen framework engineering; zero science credit']
    interpreter=Path(command[0]).resolve()
    if not interpreter.is_relative_to(project.resolve()) or not interpreter.is_file():raise ValueError('Project-owned Python required')
    return {'schema':2,'scope':SCOPE,'command':command,'cwd':str(project),'config_sha256':sha(config_path),
            'entry_sha256':sha(entry),'label':label,'timeout_seconds':seconds,'research_flag':False,'resume_flag':False,
            'status':'DRY_RUN_ONLY','entry_admission_still_required':True}

def validate_capability(request,project=PROJECT,clock=time.time):
    capability=read(bound(project,request['execution_capability']))
    if capability.get('scope')!=SCOPE or capability.get('request_sha256')!=hashlib.sha256(json.dumps({k:v for k,v in request.items() if k!='execution_capability'},sort_keys=True,separators=(',',':')).encode()).hexdigest():raise ValueError('Exact new execution capability binding required')
    state=read(project/'research/autonomy/state.json');controller=state['forward_phases']['TR17']['controller_thread_id']
    if capability.get('controller_thread_id')!=controller:raise ValueError('Sole controller identity differs')
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Existing heavy job; no probing or takeover')
    if state.get('current_user_pause') or (project/'research/autonomy/STOP').exists():raise ValueError('Controller stop applies')
    registration=state.get('engineering_scopes',{}).get(SCOPE)
    if not registration or registration.get('capability')!=request['execution_capability'] or registration.get('active') is not True:raise ValueError('New controller scope not registered')
    if not capability.get('not_before_unix',float('inf'))<=clock()<capability.get('deadline_unix',0):raise ValueError('Expired capability')
    for key in ('TR17_A_B_and_original_9750_sealed','latest_runtime_drift_rechecked','ordinary_budget_registered','final_reserves_protected',
                'new_ticket_registered','entry_route_native_A_B_accepted','process_tree_hard_stop_accepted','full_hash_ACK_and_two_points_required',
                'capacity_and_sharing_guard_accepted','independent_result_validator_bound'):
        if capability.get(key) is not True:raise ValueError('Missing actual controller evidence: '+key)
    if capability.get('maximum_seconds',0)<request['wall_seconds']:raise ValueError('Request exceeds capability')
    return capability

def reconcile(project,request,process_exit,stdout_lines):
    # Existing runner prints a JSON run_id. Missing/duplicate identity fails;
    # never infer the latest global run as the result of this invocation.
    identities=[]
    for line in stdout_lines:
        try:row=json.loads(line)
        except (ValueError,TypeError):continue
        if isinstance(row,dict) and row.get('run_id'):identities.append(row['run_id'])
    identities=set(identities)
    if len(identities)!=1:raise RuntimeError('Missing/conflicting original run_id; retain output, never retry automatically')
    run_id=identities.pop()
    if Path(run_id).name!=run_id or '/' in run_id or '\\' in run_id:raise ValueError('Invalid output run identity')
    run=project/'runs'/run_id;config=read(bound(project,request['config']))
    if read(run/'config.json')!=config:raise ValueError('Actual controlled config differs')
    attempts=read(run/'attempts.json')
    if len(attempts)!=1:raise ValueError('Original one-attempt rule violated')
    actual=attempts[0]
    if actual.get('exit_code')!=process_exit:raise ValueError('Actual child/attempt exit mismatch')
    metrics=read(run/'metrics.json') if (run/'metrics.json').exists() else None
    complete=process_exit==0 and bool(metrics and metrics.get('complete'))
    if not complete:raise RuntimeError('Original controlled job failed; immutable evidence retained')
    if metrics.get('scientific_decision_credit',metrics.get('science_credit'))!=0 or metrics.get('engineering_only') is not True:raise ValueError('No explicit zero-science engineering result')
    return {'schema':2,'complete':True,'run_id':run_id,'exit_code':process_exit,'attempts_sha256':sha(run/'attempts.json'),
            'metrics_sha256':sha(run/'metrics.json'),'science_credit':0,'performance_pass':None,
            'requires_independent_acceptance_validation':True}

def execute(request,*,project=PROJECT,launch=None):
    prepared=plan(request,project);cap=validate_capability(request,project)
    if launch is None:
        # This branch is never called during preparation. Existing runner owns
        # its hard-deadline/cgroup cleanup; timeout does not authorize retries.
        def launch(command,cwd,timeout):
            return subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=timeout,check=False)
    result=launch(prepared['command'],prepared['cwd'],min(prepared['timeout_seconds'],cap['deadline_unix']-time.time()))
    return reconcile(project,request,result.returncode,result.stdout.splitlines())

def main():
    p=argparse.ArgumentParser();p.add_argument('--request',type=Path);p.add_argument('--execute',action='store_true');args=p.parse_args()
    if args.request is None:
        if args.execute:raise ValueError('Explicit registered request required')
        print(json.dumps({'schema':2,'status':'OFFLINE_ADAPTER_READY','scope':SCOPE,'execution':'NOT_AUTHORIZED','required_entry':'scripts/run_experiment.py'}));return
    request=read(args.request)
    result=execute(request) if args.execute else plan(request)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except Exception as exc:print(json.dumps({'status':'REJECTED_OR_FAILED','exception':type(exc).__name__,'reason':str(exc),'retry':False}));raise SystemExit(2)
