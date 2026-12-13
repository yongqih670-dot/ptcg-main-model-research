"""Finite acceptance adapter entry; default is a read-only plan.

This does not issue tickets, create controllers, wait for TR17, or implement a
second native/GPU driver. A future sole-controller-signed adapter must call
the existing controlled job entry and its independent evidence validators.
Every required reference is hash bound. No adapter is shipped as approved.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
PROJECT=ROOT.parents[4]
SCOPE='TR17-framework-candidate-acceptance-20261106'
ORDER=[{'arm':a,'variant':v,'case':i+1} for a in ('A','B') for i,v in enumerate(('baseline','candidate','candidate','baseline'))]

class Rejected(ValueError):pass

def require(value,message):
    if not value:raise Rejected(message)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text('utf-8-sig'))
def reference(ref,project=PROJECT):
    require(type(ref) is dict and set(ref)=={'path','sha256'},'Complete path/hash reference required')
    path=(project/ref['path']).resolve()
    require(path.is_relative_to(project.resolve()) and path.is_file() and not path.is_symlink(),'Reference outside project or absent')
    require(path.stat().st_size<=2**20,'Only small control/provenance references may be read here')
    require(sha(path)==ref['sha256'],'Control reference hash changed')
    return path

def validate(request,*,role,project=PROJECT,clock=None):
    clock=dt.datetime.now(dt.timezone.utc).timestamp() if clock is None else clock
    require(role=='sole_research_controller','Explicit sole research controller role required')
    require(request.get('schema')==1 and request.get('scope')==SCOPE,'New engineering scope required')
    require(request.get('mode')=='isolated_engineering' and request.get('science_credit')==0,'No new science or runtime activation')
    state=read(project/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
    controller=phase['controller_thread_id']
    require(request.get('controller_thread_id')==controller,'Controller identity differs')
    closure=read(reference(request.get('TR17_closure'),project))
    require(closure.get('complete') is True and closure.get('A_sealed') is True and closure.get('B_sealed') is True
        and closure.get('frozen_evaluation_BO3')==9750 and closure.get('evaluation_sealed') is True,'Both arms AND original 9750 BO3 evaluation must be sealed')
    require(phase.get('status') in ('complete','completed','closed'),'Live science phase is not closed')
    freeze=read(reference(request.get('freeze'),project))
    require(freeze.get('status')=='FROZEN_BEFORE_MEASUREMENT' and freeze.get('order')==ORDER,'New exact 8-case protocol freeze required')
    for key in ('baseline_manifest','candidate_manifest','input_manifest','environment_manifest','hardware_manifest','protocol'):
        reference(freeze.get(key),project)
    require(freeze.get('coverage')=={'whole_BO3':True,'long_sequences':True,'partial_PPO':True,'real_archive_payloads':True},'Actual input coverage incomplete')
    registration=read(reference(request.get('registration'),project))
    ticket=read(reference(request.get('ticket'),project))
    run=request.get('run_id');require(isinstance(run,str) and run.startswith('candidate-'),'Fresh engineering run ID required')
    require(registration.get('run_id')==run and registration.get('controller_thread_id')==controller
            and registration.get('scope')==SCOPE and registration.get('ticket')==request['ticket'],'Sole-controller registration mismatch')
    require((state.get('active_job') or {}).get('run_id')==run,'Must be the registered sole active controlled job')
    require(ticket.get('run_id')==run and ticket.get('scope')==SCOPE and ticket.get('attempt')==1
            and ticket.get('science_credit')==0 and ticket.get('new_ticket') is True,'Old or foreign tickets forbidden')
    require(ticket.get('freeze')==request['freeze'] and ticket.get('case')==request.get('case'),'Ticket input/case binding differs')
    for k in ('issued_unix','deadline_unix','execution_seconds'):
        require(type(ticket.get(k)) in (float,int) and math.isfinite(ticket[k]),'Finite bounded ticket required')
    require(ticket['issued_unix']<=clock<ticket['deadline_unix']<=ticket['issued_unix']+86400
            and 0<ticket['execution_seconds']<=ticket['deadline_unix']-clock,'Expired or unbounded ticket')
    require(ticket.get('issued_unix',0)>closure.get('sealed_unix',float('inf')),'Ticket must follow complete TR17 closure')
    budget=read(reference(request.get('budget'),project))
    require(budget.get('run_id')==run and budget.get('registered') is True and budget.get('final_reserves_protected') is True
        and budget.get('ordinary_seconds_available',-1)>=ticket['execution_seconds'],'New ordinary budget allocation required')
    require(budget.get('scope')==SCOPE and budget.get('includes_preparation_archive_recovery_failures') is True,'Full-cost budget required')
    policy_path=project/'research/autonomy/policy.json';policy=read(policy_path)['budget']
    require(budget.get('policy_sha256')==sha(policy_path),'Current policy binding required')
    kind=budget.get('kind');require(kind in ('cpu','gpu'),'Budget resource kind required')
    available=(policy[kind+'_job_wall_hours_max']-policy[kind+'_job_wall_hours_reserved_final']
               -state['budget_used'][kind+'_job_wall_hours'])*3600
    require(0<budget['ordinary_seconds_available']<=available,'Claimed ordinary budget exceeds live ledger after final reserve')
    resources=read(reference(request.get('resources'),project))
    require(resources.get('run_id')==run and 0<=clock-resources.get('observed_unix',0)<=30,'Fresh real resource/identity admission required')
    for key in ('exact_process_identity','no_other_heavy_job','sharing_guards','capacity_gate','hard_stop','actual_transport_guard'):
        require(resources.get(key) is True,'Resource guard absent: '+key)
    require(resources.get('checkpoint_max_seconds')==800 and resources.get('reserve_floor_seconds',0)>=240
            and resources.get('adaptive_high_water_reserve') is True,'Reliable completion cadence repair required')
    drift=read(reference(request.get('drift_recheck'),project))
    require(drift.get('all_latest_accepted_repairs_bound') is True and drift.get('unresolved_drift')==[]
            and drift.get('freeze')==request['freeze'],'Latest production repair drift must be reconciled')
    adapter=read(reference(request.get('adapter_registration'),project))
    require(adapter.get('controller_thread_id')==controller and adapter.get('scope')==SCOPE
        and adapter.get('registration')==request['registration'],'Adapter ownership mismatch')
    require(adapter.get('accepted_guard_contract')==['same_controlled_entry','no_new_science','no_checkpoint_adoption',
        'hard_deadline','process_tree','memory','disk','GPU_sharing','full_hash_ACK','independent_result_validation'],
        'Adapter actual guard acceptance required')
    entry=reference(adapter.get('entrypoint'),project)
    require(entry.suffix=='.py','Bound Python controlled adapter required')
    require(request.get('case') in ORDER,'Case outside frozen serial order')
    require(registration.get('case')==request['case'],'Registered case/order mismatch')
    position=ORDER.index(request['case']);prior=registration.get('prior_case_receipts')
    require(type(prior) is list and len(prior)==position,'Serial predecessor receipts required')
    for index,ref in enumerate(prior):
        previous=read(reference(ref,project))
        require(previous.get('case')==ORDER[index] and previous.get('complete') is True
            and previous.get('all_results_retained') is True and previous.get('freeze')==request['freeze'],
            'Prior case must be closed and retained in frozen order')
    require(request.get('output_root')==str((ROOT/'future_acceptance'/run).relative_to(PROJECT)).replace('\\','/'),'New isolated output only')
    return {'entrypoint':str(entry),'ticket':ticket,'run_id':run,'case':request['case'],'status':'ADMITTED_FOR_CONTROLLED_ADAPTER'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--request',type=Path);p.add_argument('--role',default='engineering_preparer')
    p.add_argument('--execute',action='store_true');args=p.parse_args()
    if args.request is None:
        require(not args.execute,'Execution requires a complete new request')
        print(json.dumps({'status':'UNFROZEN_NOT_RUN','order':ORDER,'default':'PLAN_ONLY',
            'required':'TR17 A+B+9750 closure; fresh drift freeze, controller registration, ticket, budget, resources and accepted adapter'}));return
    request=read(args.request);admitted=validate(request,role=args.role)
    if not args.execute:print(json.dumps(admitted));return
    # The registered adapter owns actual local/server process guards; this
    # launcher has no authority to start science or forge its result receipt.
    command=[sys.executable,'-B',admitted['entrypoint'],'--request',str(args.request.resolve())]
    result=subprocess.run(command,check=False,timeout=admitted['ticket']['execution_seconds'])
    raise SystemExit(result.returncode)

if __name__=='__main__':
    try:main()
    except (Rejected,KeyError,TypeError,FileNotFoundError) as exc:
        print(json.dumps({'status':'REJECTED','reason':str(exc)}));raise SystemExit(2)
