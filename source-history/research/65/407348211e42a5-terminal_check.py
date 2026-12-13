from common import *
from bounded_capture import run_query
CODE=r'''
import hashlib,json,os,pathlib,resource,signal,time
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
ROOT=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid()==1005
assert json.loads((ROOT/'.ptcg-owner.json').read_text())=={'root':str(ROOT),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
PARAMS=__PARAMS__
case=ROOT/'engineering'/PARAMS['case'];assert case.resolve()==case and case.stat().st_uid==1005
assert hashlib.sha256((case/'manifest.json').read_bytes()).hexdigest()==PARAMS['manifest_sha256']
original=json.loads((case/'result-GPU.json').read_text());assert original['returncode']==0 and original['final']['MainPID']=='0' and original['independently_empty_original_cgroup']
def scan():
 matches=[];errors=[];owned=0
 for p in pathlib.Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   if p.stat().st_uid!=1005:continue
   owned+=1;args=(p/'cmdline').read_bytes().split(b'\x00')
   if b'-c' not in args:continue
   index=args.index(b'-c')+1
   if index>=len(args):continue
   h=hashlib.sha256(args[index]).hexdigest()
   if h not in PARAMS['old_command_code_SHA256']:continue
   stat=(p/'stat').read_text().rsplit(')',1)[1].split()
   matches.append({'pid':int(p.name),'uid':1005,'parent_pid':int(stat[1]),'start_ticks':int(stat[19]),'state':stat[0],'exact_command_code_sha256':h})
  except (FileNotFoundError,ProcessLookupError):pass
  except PermissionError:errors.append(int(p.name))
 return {'matches':matches,'permission_denied_owned_PIDs':errors,'owned_processes_scanned':owned,'at_unix':time.time(),'at_monotonic':time.monotonic()}
first=scan();time.sleep(.1);second=scan()
assert not first['permission_denied_owned_PIDs'] and not second['permission_denied_owned_PIDs'],'Own-process scan incomplete'
out={'status':'OLD_REQUEST_CODE_NOT_RUNNING' if not first['matches'] and not second['matches'] else 'BLOCKED_OLD_REQUEST_PROCESS_PRESENT',
 'two_actual_proc_snapshots':[first,second],'old_request_nonce':PARAMS['old_nonce'],'old_request_deadline_unix':PARAMS['old_deadline'],
 'original_RPC_exitcode':'UNKNOWN; no READY/TERMINAL was received','absence_proof':'Actual UID1005 /proc command-code SHA and birth-identity scans, not inferred merely from elapsed wall time.',
 'old180second_fee_not_refunded':True,'GPU_original_terminal_evidence_reused':True,'GPU_queries_or_GPU_work':0,'server_files_written':0}
print(json.dumps(out))
'''
def main():
    old=read(OLD/'reports/new-archive/rpc-4/request.json');params={**read(R/'SCOPE.json')['source'],'old_nonce':old['nonce'],'old_deadline':old['deadline_unix'],
      'old_command_code_SHA256':sorted({sha(OLD/'archive_server.py'),hashlib.sha256((OLD/'archive_server.py').read_text(encoding='utf-8').encode()).hexdigest()})}
    code=CODE.replace('__PARAMS__',repr(params));logical='original-request-terminal-check'
    for attempt in range(2):
        folder=register_connection(logical,attempt,30);started=time.monotonic()
        row=run_query([*SSH,'/usr/bin/python3','-B','-c',shlex.quote(code)],29,time.monotonic()+31)
        save(folder/'bounded-result.json',row);elapsed=time.monotonic()-started
        charge('terminal-check',elapsed,'Actual bounded no-stdin ownership/original command-code PID terminal check; no GPU queries',attempt=attempt)
        if row['returncode']==0 and not row['timed_out'] and row['reaped']:
            value=json.loads(row['stdout']);save(R/'reports/ORIGINAL_RPC_TERMINAL.json',value);print(json.dumps(value))
            assert value['status']=='OLD_REQUEST_CODE_NOT_RUNNING','Identity/terminal blocked, never kill unknown processes'
            return
        transport=row['returncode']==255 and ('Connection closed' in row['stderr'] or 'Connection reset' in row['stderr']) and not row['stdout']
        if not transport or attempt:raise RuntimeError('Terminal identity remains blocked; no more probes')
    raise AssertionError('Unreachable')
if __name__=='__main__':main()
