from common import *
from session import Session,SessionError,retryable_preauth
from sink import GzipSink
from archive_protocol import digest,complete,validate_rows
import base64,math,os,subprocess,sys
def reference():return read(ORIGINAL/'reports/new-archive/rpc-3/result.json')['census']
def initial_index():
    result={}
    for n,h in read(ORIGINAL/'reports/FROZEN_SOURCES.json').items():
        p=ORIGINAL/n;assert sha(p)==h;result[h]={'kind':'exact_retained_original_file','source':str(p),'bytes':p.stat().st_size}
    for base in [PARENT/'reports',R/'reports']:
        for p in base.glob('**/objects/*.bin'):
            h=sha(p);assert h==p.stem;result[h]={'kind':'exact_retained_original_file','source':str(p),'bytes':p.stat().st_size}
    return result
def wire_plan(rows,index):
    validate_rows(rows);groups=[];current=[]
    def cost(group):
        work=sum(2*r['bytes']+64*2**10 for r in group);wire=sum(r['gzip_wire_bytes_upper'] for r in group if r['sha256'] not in index)
        return work,math.ceil((work/(4*2**20)+wire/(128*2**10))*1.3+30)
    for row in sorted(rows,key=lambda r:r['path']):
        assert cost([row])[0]<=128*2**20 and cost([row])[1]<=300
        work,seconds=cost(current+[row])
        if current and (work>128*2**20 or seconds>300):groups.append(current);current=[]
        current.append(row)
    if current:groups.append(current)
    return [{'id':i,'rows':g,'sha256':digest(g),'work_bytes_upper':cost(g)[0],'forecast_seconds_with30pct':cost(g)[1]} for i,g in enumerate(groups)]
class Work:
    def __init__(self,session,folder):self.s=session;self.folder=folder;self.index=initial_index();self.verified=set();self.jobs=[]
    def request(self,label,body,limit):
        folder=self.folder/(str(self.s.seq).zfill(2)+'-'+label);folder.mkdir()
        request={**body,'source':self.s.params['source'],'fixed_source':self.s.params['source'],'nonce':uuid.uuid4().hex,
          'deadline_unix':min(self.s.params['deadline_unix']-2,time.time()+limit-5)}
        if body['action']=='shard':request['known_hashes']=sorted(self.index)
        sink=GzipSink(self.index,folder/'objects',self.verified);state={'census':None,'shard':None,'probe':None};primary=None
        def consume(row):
            event=row['event']
            if event=='READY':assert row['uid']==1005 and row['cores']==1 and row['CUDA_VISIBLE_DEVICES']=='' and row['server_files_written']==0
            elif event=='PROBE':assert row['source']==request['source'] and row['nonce']==request['nonce'];state['probe']=row
            elif event=='CENSUS':assert state['census'] is None and row['case']==request['source']['case'];validate_rows(row['rows']);state['census']=row['rows']
            elif event=='FILE':
                expected=request['rows'][len(sink.rows)];assert all(row[k]==v for k,v in expected.items()),'Original metadata changed'
                sink.header({k:v for k,v in row.items() if k!='event'})
            elif event=='DATA':
                m=sink.data(row);return {**{k:v for k,v in row.items() if k!='data'},**m}
            elif event=='FILE_END':sink.finish(row)
            elif event=='SHARD_COMPLETE':
                assert state['shard'] is None and row['rows']==sink.rows and row['shard_id']==request['shard_id'] and row['request_rows_sha256']==request['request_rows_sha256']
                state['shard']={k:v for k,v in row.items() if k!='event'};state['shard']['all_exact_local_bytes_verified']=True
            elif event=='TERMINAL':assert row['server_files_written']==0
            else:raise ValueError('Unexpected CPU-only response')
            return row
        try:
            proof=self.s.request(request,folder,consume,limit)
            assert sink.current is None
            if body['action']=='probe':assert state['probe'] is not None
            if body['action']=='census':assert state['census'] is not None
            if body['action']=='shard':assert state['shard'] is not None
            value={'status':'PASS_IN_SAME_SERIAL_SESSION','state':state,'request_proof':proof,'new_raw_exported_bytes':sink.exported,'native_exit_accounted_at_session_end':True}
            save(folder/'RESULT.json',value);self.jobs.append(value);return state
        except BaseException as e:primary=e;save(folder/'FIRST_EXCEPTION.json',{'type':type(e).__name__,'error':str(e)});raise
        finally:
            try:sink.close_partial()
            except BaseException as e:
                save(folder/'CLEANUP_EXCEPTION.json',{'error':str(e),'primary_preserved':primary is not None})
                if primary is None:raise
            save(folder/'VERIFIED_OBJECT_INDEX.json',self.index)
    def run(self):
        frozen=reference()
        self.request('small-request',{'action':'probe','work_bytes_upper':0},30)
        small=next(r for r in frozen if r['path']=='manifest.json');rows=[small]
        self.request('small-original',{'action':'shard','rows':rows,'shard_id':0,'request_rows_sha256':digest(rows),'work_bytes_upper':2*small['bytes']+64*2**10},60)
        initial=self.request('initial-census',{'action':'census','work_bytes_upper':256*2**20},90)['census']
        assert initial==frozen,'Exact original62file path/identity/SHA/wire census changed'
        groups=wire_plan(initial,self.index);assert len(groups)+4+1<=8
        save(R/'reports/FROZEN_TRANSFER_PLAN.json',{'original_rows':initial,'shards':groups,'all_operations_same_authenticated_connection':True})
        results=[]
        for g in groups:
            state=self.request('missing-shard-'+str(g['id']),{'action':'shard','rows':g['rows'],'shard_id':g['id'],'request_rows_sha256':g['sha256'],'work_bytes_upper':g['work_bytes_upper']},300);results.append(state['shard'])
        final=self.request('final-census',{'action':'census','work_bytes_upper':256*2**20},90)['census']
        archive=complete(initial,final,groups,results);assert len(archive['files'])==62 and sum(r['bytes'] for r in archive['files'])==20658023
        save(R/'reports/ARCHIVE_BYTES_COMPLETE_PENDING_SESSION_EXIT.json',archive);save(R/'reports/VERIFIED_ORIGINALS.json',self.index)
        session=self.s.close(self.folder/'session-close');assert session['returncode']==0 and session['session_terminal']['exitcode']==0
        save(R/'reports/COMPLETE_ARCHIVE.json',archive)
        save(R/'reports/AUTHENTICATED_SESSION_PASS.json',{'session_result':session,'requests':len(self.jobs),'all_peer_PIDs':[j['request_proof']['READY']['pid'] for j in self.jobs],
          'source_case_unchanged':True,'same_SSH_process':True,'server_files_written':0,'GPU_work':False})
        print(json.dumps({'status':'ALL62_FULL_ORIGINALS_COMPLETE_SAME_AUTHENTICATED_SESSION','files':62,'raw_bytes':20658023,'requests':len(self.jobs),'peer_PID':session['hello']['pid']}))
def main():
    guard(900);assert not (R/'reports/EXECUTION_START.json').exists()
    save(R/'reports/EXECUTION_START.json',{'at_unix':time.time(),'SSH_attempts_max':3,'backoff_seconds':[30,60],'new_GPU_jobs':0})
    import psutil
    assert psutil.virtual_memory().available>=8*2**30 and psutil.disk_usage(str(P)).free>=20*2**30
    inner=(R/'archive_server.py').read_text(encoding='utf-8');server=(R/'session_server.py').read_text(encoding='utf-8')
    for attempt in range(3):
        if attempt:
            delay=[30,60][attempt-1];guard(delay+850);start=time.monotonic();time.sleep(delay)
            charge('fixed-backoff-'+str(attempt),time.monotonic()-start,'Full fixed interval counted conservatively inside original CPU cap; no active remote work')
        guard(750);folder=R/'reports'/('SSH-attempt-'+str(attempt));folder.mkdir();start=time.monotonic()
        params={'session_id':uuid.uuid4().hex,'inner_source_sha256':hashlib.sha256(inner.encode()).hexdigest(),'source':read(R/'SCOPE.json')['source'],
          'deadline_unix':time.time()+590,'requests_max':8}
        code=server+'\nentry('+repr(params)+','+repr(base64.b64encode(inner.encode()).decode())+')\n'
        save(folder/'REGISTRATION.json',{'attempt':attempt,'params':params,'session_source_sha256':hashlib.sha256(code.encode()).hexdigest(),'whole_seconds_max':600,'hello_timeout_seconds':20})
        session=None;failed=None
        try:
            session=Session([*SSH,'/usr/bin/python3','-I','-B','-c',shlex.quote(code)],params,folder,600,20)
            Work(session,folder).run();return
        except SessionError as e:
            failed=e.report
            if not retryable_preauth(failed) or attempt==2:raise
            print(json.dumps({'status':'PREAUTH_REFUSAL_ONLY_RETRY_AFTER_FIXED_INTERVAL','attempt':attempt,'next_delay_seconds':[30,60][attempt],'request_bytes_sent':failed['request_pipe_bytes']}),flush=True)
        except BaseException as e:
            if session and not session.finished:
                try:session.fail(e)
                except SessionError as se:failed=se.report
            raise
        finally:
            elapsed=time.monotonic()-start
            if failed is not None and retryable_preauth(failed):charged=max(20,elapsed)
            elif failed is not None and failed.get('session_terminal') is None:charged=max(600,elapsed)
            else:charged=elapsed
            charge('authenticated-session-attempt-'+str(attempt),charged,'One complete serial SSH session wall including all requests; no per-request double count. Failed preauth reserved20s, uncertain authenticated termination reserved600s.',actual_local_wall_seconds=elapsed,
              conservative_extra_seconds=charged-elapsed)
    raise RuntimeError('Three authentication attempts exhausted')
if __name__=='__main__':
    try:main()
    except BaseException as e:
        if not (R/'reports/STOP.json').exists():save(R/'reports/STOP.json',{'status':'SERIAL_CPU_COMPLETION_STOPPED','type':type(e).__name__,'error':str(e),'no_further_connections_or_compute':True})
        raise
