from common import *
import math,sys
from transport import exchange,RPCError
from wrapper import wrap
from sink import GzipSink
from archive_protocol import digest,complete,validate_rows
from bounded_capture import run_query
def reference():return read(OLD/'reports/new-archive/rpc-3/result.json')['census']
def index_sources():
    values={}
    for n,h in read(OLD/'reports/FROZEN_SOURCES.json').items():
        p=OLD/n;assert sha(p)==h;values[h]={'kind':'exact_retained_original_file','source':str(p),'bytes':p.stat().st_size}
    return values
class Client:
    def __init__(self):
        assert read(R/'reports/ORIGINAL_RPC_TERMINAL.json')['status']=='OLD_REQUEST_CODE_NOT_RUNNING'
        self.index=index_sources();self.verified=set()
        for p in sorted((R/'reports').glob('conn-*/objects/*.bin')):
            h=sha(p);assert h==p.stem;self.index[h]={'kind':'exact_retained_original_file','source':str(p),'bytes':p.stat().st_size}
    def rpc(self,logical,body,limit):
        for attempt in range(2):
            folder=register_connection(logical,attempt,limit);start=time.monotonic();nonce=uuid.uuid4().hex
            request={**body,'nonce':nonce,'deadline_unix':time.time()+limit-10,'source':read(R/'SCOPE.json')['source'],'fixed_source':read(R/'SCOPE.json')['source']}
            if body['action']=='shard':request['known_hashes']=sorted(self.index)
            save(folder/'REQUEST.json',request)
            inner=(R/'archive_server.py').read_text(encoding='utf-8');code=wrap(inner,nonce,request['deadline_unix'])
            command=[SSH[0],'-v',*SSH[1:],'/usr/bin/python3','-I','-B','-c',shlex.quote(code)]
            save(folder/'COMMAND_IDENTITY.json',{'wrapper_code_sha256':hashlib.sha256(code.encode()).hexdigest(),'inner_source_sha256':hashlib.sha256(inner.encode()).hexdigest(),'nonce':nonce,'logical':logical,'attempt':attempt,'no_GPU_queries':True})
            sink=GzipSink(self.index,folder/'objects',self.verified);state={'census':None,'shard':None,'probe':None};report=None;error=None
            def consume(row):
                event=row['event']
                if event=='READY':assert row['uid']==1005 and row['cores']==1 and row['CUDA_VISIBLE_DEVICES']=='' and row['server_files_written']==0
                elif event=='PROBE':assert row['nonce']==nonce and row['source']==request['source'];state['probe']=row
                elif event=='CENSUS':
                    assert state['census'] is None and row['case']==request['source']['case'];validate_rows(row['rows']);state['census']=row['rows']
                elif event=='FILE':
                    expected=request['rows'][len(sink.rows)];assert all(row[k]==v for k,v in expected.items()),'Bound original metadata changed'
                    sink.header({k:v for k,v in row.items() if k!='event'})
                elif event=='DATA':
                    meta=sink.data(row);return {**{k:v for k,v in row.items() if k!='data'},**meta}
                elif event=='FILE_END':sink.finish(row)
                elif event=='SHARD_COMPLETE':
                    assert state['shard'] is None and row['rows']==sink.rows and sink.current is None
                    assert row['case']==request['source']['case'] and row['shard_id']==request['shard_id'] and row['request_rows_sha256']==request['request_rows_sha256']
                    state['shard']={k:v for k,v in row.items() if k!='event'};state['shard']['all_exact_local_bytes_verified']=True
                elif event=='TERMINAL':assert row['server_files_written']==0
                else:raise ValueError('Unexpected read-only protocol event')
                return row
            try:
                report=exchange(command,request,nonce,folder,limit,consume,expected_source_sha256=hashlib.sha256(inner.encode()).hexdigest())
                assert sink.current is None
                if body['action']=='probe':assert state['probe'] is not None
                if body['action']=='census':assert state['census'] is not None
                if body['action']=='shard':assert state['shard'] is not None
                save(folder/'RESULT.json',{'status':'PASS','state':state,'transport_sha256':sha(folder/'TRANSPORT.json'),'new_raw_bytes_exported':sink.exported,'original_case_unchanged':True,'GPU_work':False})
                return state
            except BaseException as e:
                error=e;report=e.report if isinstance(e,RPCError) else report
                save(folder/'FIRST_EXCEPTION.json',{'type':type(e).__name__,'error':str(e),'report':report,'partials_preserved':True})
            finally:
                try:sink.close_partial()
                except BaseException as e:
                    save(folder/'CLEANUP_EXCEPTION.json',{'type':type(e).__name__,'error':str(e),'primary_preserved':error is not None})
                    if error is None:error=e
                elapsed=time.monotonic()-start
                uncertain=report is None or report.get('remote_TERMINAL') is None
                charged=max(elapsed,limit) if uncertain else elapsed
                charge(logical+'-attempt'+str(attempt),charged,'Actual CPU RPC wall; if remote terminal unverified conservatively reserve the fixed job cap. No old fee returned.',actual_local_wall_seconds=elapsed,unverified_extra_reserve_seconds=charged-elapsed)
                save(R/'reports'/('PROOFS_AFTER_'+folder.name+'.json'),self.index)
            if not isinstance(error,RPCError) or not error.report['confirmed_transport_interruption'] or attempt:
                raise error
            # A recovery is allowed only after actual absence verification of the
            # exact old wrapper nonce/code identity, never from elapsed time alone.
            self.verify_failed_wrapper_gone(logical,hashlib.sha256(code.encode()).hexdigest(),nonce)
        raise AssertionError('No third attempt')
    def verify_failed_wrapper_gone(self,logical,code_sha,nonce):
        folder=register_connection(logical+'-recovery-terminal',0,30,extra_connection=True);start=time.monotonic()
        code='''import hashlib,json,os,pathlib,signal,time
signal.alarm(20);assert os.getuid()==1005
found=[];denied=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=1005:continue
  args=(p/'cmdline').read_bytes().split(b'\\x00')
  if b'-c' in args:
   n=args.index(b'-c')+1
   if n<len(args) and hashlib.sha256(args[n]).hexdigest()==__HASH__:found.append(int(p.name))
 except (FileNotFoundError,ProcessLookupError):pass
 except PermissionError:denied.append(int(p.name))
print(json.dumps({'nonce':__NONCE__,'exact_code_match_PIDs':found,'permission_denied':denied,'at_unix':time.time(),'server_files_written':0}))
'''.replace('__HASH__',repr(code_sha)).replace('__NONCE__',repr(nonce))
        row=run_query([*SSH,'/usr/bin/python3','-B','-c',shlex.quote(code)],29,time.monotonic()+31)
        save(folder/'TERMINAL_CHECK.json',row);charge('recovery-identity',time.monotonic()-start,'Actual exact failed-wrapper code/nonce absence check before the only allowed request recovery')
        assert row['returncode']==0 and not row['timed_out'] and row['reaped'],'Recovery terminal remains unverified; stop'
        value=json.loads(row['stdout']);assert not value['exact_code_match_PIDs'] and not value['permission_denied'],'Previous CPU worker still active or identity blocked; do not overlap/retry'
        save(folder/'ABSENCE_VERIFIED.json',value)
def group(rows,index):
    values=[];current=[]
    def costs(rs):
        work=sum(2*r['bytes']+64*2**10 for r in rs);wire=sum(r['gzip_wire_bytes_upper'] for r in rs if r['sha256'] not in index)
        return work,math.ceil((work/(4*2**20)+wire/(128*2**10))*1.3+30)
    for row in sorted(rows,key=lambda r:r['path']):
        assert costs([row])[1]<=300 and costs([row])[0]<=128*2**20
        w,s=costs(current+[row])
        if current and (s>300 or w>128*2**20):values.append(current);current=[]
        current.append(row)
    if current:values.append(current)
    return [{'id':i,'rows':rs,'sha256':digest(rs),'work_bytes_upper':costs(rs)[0],'whole_seconds_forecast_with30pct':costs(rs)[1]} for i,rs in enumerate(values)]
def main():
    stage=sys.argv[1];client=Client();frozen=reference()
    if stage=='small-request':
        value=client.rpc('small-readonly-request',{'action':'probe','work_bytes_upper':0},60);save(R/'reports/SMALL_REQUEST_PASS.json',value)
    elif stage=='small-file':
        assert (R/'reports/SMALL_REQUEST_PASS.json').exists();row=next(r for r in frozen if r['path']=='manifest.json');rows=[row]
        value=client.rpc('small-original',{'action':'shard','rows':rows,'shard_id':0,'request_rows_sha256':digest(rows),'work_bytes_upper':2*row['bytes']+64*2**10},90)
        save(R/'reports/SMALL_ORIGINAL_PASS.json',value)
    elif stage=='complete':
        assert (R/'reports/SMALL_ORIGINAL_PASS.json').exists()
        initial=client.rpc('initial-census',{'action':'census','work_bytes_upper':256*2**20},120)['census']
        assert initial==frozen,'Original62file namespace/identity/hash changed; do not ignore differences'
        groups=group(initial,client.index);save(R/'reports/FROZEN_TRANSFER_PLAN.json',{'shards':groups,'rows':initial,'missing_unique_objects':len({r['sha256'] for r in initial if r['sha256'] not in client.index}),'initial_census_exact_original':True})
        results=[]
        for g in groups:
            state=client.rpc('missing-shard-'+str(g['id']),{'action':'shard','rows':g['rows'],'shard_id':g['id'],'request_rows_sha256':g['sha256'],'work_bytes_upper':g['work_bytes_upper']},300);results.append(state['shard'])
        final=client.rpc('final-census',{'action':'census','work_bytes_upper':256*2**20},120)['census'];value=complete(initial,final,groups,results)
        assert len(value['files'])==62 and sum(r['bytes'] for r in value['files'])==20658023
        save(R/'reports/VERIFIED_ORIGINALS.json',client.index);save(R/'reports/COMPLETE_ARCHIVE.json',value)
        print(json.dumps({'status':'ALL62_FILES_COMPLETE_ORIGINAL_CENSUS_EXACT','files':len(value['files']),'raw_bytes':sum(r['bytes'] for r in value['files'])}));return
    else:raise ValueError('CPU-only small-request/small-file/complete roles')
    print(json.dumps({'status':'PASS','stage':stage,'new_GPU_jobs':0}))
if __name__=='__main__':
    try:main()
    except BaseException as e:
        if not (R/'reports/STOP.json').exists():save(R/'reports/STOP.json',{'status':'CPU_COMPLETION_STOPPED','type':type(e).__name__,'error':str(e),'no_budget_or_GPU_or_scope_expansion':True})
        raise
