from common import *
import base64,math,os,threading,zlib,sys
from archive_protocol import plan,complete,digest
from accepted_client import Sink

def unpack(row):
    assert row['codec']=='gzip' and 0<row['raw_chunk_bytes']<=2**20
    encoded=base64.b64decode(row['data'],validate=True)
    assert len(encoded)<=2**20+4096 and hashlib.sha256(encoded).hexdigest()==row['gzip_chunk_sha256']
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS);raw=decoder.decompress(encoded,row['raw_chunk_bytes']+1)
    assert decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data
    assert len(raw)==row['raw_chunk_bytes'] and hashlib.sha256(raw).hexdigest()==row['raw_chunk_sha256']
    return raw
class GzipSink(Sink):
    def data(self,row):
        raw=unpack(row);return super().data({**row,'data':base64.b64encode(raw).decode()})

class Archive:
    def __init__(self,label,spec,index):
        self.label=label;self.spec=spec;self.index=index;self.verified=set();self.folder=R/'reports'/label;self.folder.mkdir()
    def rpc(self,request):
        guard(180+150);existing=list((R/'reports').glob('archive-rpc-*.json'));assert len(existing)<8
        number=len(existing);folder=self.folder/('rpc-'+str(number));folder.mkdir();start=time.monotonic()
        request={**request,'source':self.spec,'nonce':uuid.uuid4().hex,'deadline_unix':time.time()+170};save(folder/'request.json',request)
        # Registration is immutable even when a job fails.
        save(R/'reports'/('archive-rpc-'+str(number)+'.json'),{'folder':str(folder),'source':self.spec,'action':request['action'],'attempt':1,'maximum_seconds':180})
        code=(R/'archive_server.py').read_text(encoding='utf-8');command=[*SSH,'/usr/bin/python3','-I','-B','-c',shlex.quote(code)]
        process=None;ready=terminal=census=shard=None;timer=None;failed=False;sink=GzipSink(self.index,self.folder/'objects',self.verified)
        try:
            with (folder/'stderr.txt').open('x',encoding='utf-8') as err,(folder/'wire-control-and-chunk-hashes.jsonl').open('x',encoding='utf-8') as wire:
                process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',bufsize=1)
                timer=threading.Timer(180,lambda:process.kill() if process.poll() is None else None);timer.daemon=True;timer.start()
                process.stdin.write(json.dumps(request,separators=(',',':'))+'\n');process.stdin.close()
                while True:
                    line=process.stdout.readline(2*2**20)
                    if not line:break
                    assert len(line)<2*2**20 and line.endswith('\n'),'Truncated or oversized response'
                    row=json.loads(line);event=row['event']
                    if event=='READY':
                        assert ready is None and row['nonce']==request['nonce'] and row['uid']==1005 and row['CUDA_VISIBLE_DEVICES']=='' and row['cores']==1 and row['server_files_written']==0;ready=row
                    else:
                        assert ready is not None
                        if event=='CENSUS':assert census is None;census=row['rows']
                        elif event=='FILE':sink.header({k:v for k,v in row.items() if k!='event'})
                        elif event=='DATA':
                            meta=sink.data(row);row={k:v for k,v in row.items() if k!='data'};row.update(meta)
                        elif event=='FILE_END':sink.finish(row)
                        elif event=='SHARD_COMPLETE':
                            assert shard is None and row['rows']==sink.rows
                            shard={k:v for k,v in row.items() if k!='event'};shard['all_exact_local_bytes_verified']=True
                        elif event=='TERMINAL':
                            assert terminal is None and row['nonce']==request['nonce'] and row['exitcode']==0 and (row['pid'],row['start_ticks'])==(ready['pid'],ready['start_ticks']);terminal=row
                        else:raise ValueError('Unexpected role response')
                    wire.write(json.dumps(row,separators=(',',':'))+'\n');wire.flush()
                rc=process.wait(timeout=5)
                assert rc==0 and terminal is not None and sink.current is None and time.monotonic()-start<180,'Native terminal/full bytes unavailable'
                value={'status':'PASS','census':census,'shard':shard,'remote_identity':ready,'terminal':terminal,'native_exitcode':rc,'new_raw_exported_bytes':sink.exported}
                save(folder/'result.json',value);return value
        except BaseException as e:
            failed=True
            save(folder/'FAILURE.json',{'status':'FAILURE_STOP_NO_RETRY','error':str(e),'type':type(e).__name__,'ready':ready,'terminal':terminal})
            if not (R/'reports/STOP_LOSS.json').exists():save(R/'reports/STOP_LOSS.json',{'status':'REQUIRED_ARCHIVE_CHAIN_FAILED_NO_AUTOMATIC_RETRY','stage':self.label,'GPU_started':(R/'reports/GPU-ATTEMPT.json').exists(),'error':str(e)})
            raise
        finally:
            if timer:timer.cancel()
            if process and process.poll() is None:process.kill();process.wait(timeout=5)
            try:sink.close_partial()
            except BaseException as e:
                save(folder/'CLEANUP_FAILURE.json',{'error':str(e),'primary_preserved':failed})
                if not failed:raise
            receipt('CPU','archive-'+self.label+'-'+str(number),start,method='Actual CPU read-only streaming original SHA/gzip chunk/durable sink RPC; children included once')
    def run(self):
        initial=self.rpc({'action':'census','work_bytes_upper':256*2**20})['census'];shards=plan(initial);results=[]
        for group in shards:
            missing_wire=sum(r['gzip_wire_bytes_upper'] for r in group['rows'] if r['sha256'] not in self.index)
            forecast=math.ceil((group['work_bytes_upper']/(4*2**20)+missing_wire/(128*2**10))*1.3+30)
            assert forecast<=180,'Measured compressed wire/read+30pct cannot fit one fixed archive job'
            save(self.folder/('shard-plan-'+str(group['id'])+'.json'),{**group,'missing_wire_upper_bytes':missing_wire,'wire_goodput_forecast_bytes_s':128*2**10,'whole_seconds_forecast_with30pct':forecast})
            value=self.rpc({'action':'shard','rows':group['rows'],'known_hashes':sorted(self.index),'shard_id':group['id'],'request_rows_sha256':group['sha256'],'work_bytes_upper':group['work_bytes_upper']})
            results.append(value['shard'])
        final=self.rpc({'action':'census','work_bytes_upper':256*2**20})['census'];value=complete(initial,final,shards,results)
        save(self.folder/'VERIFIED_ORIGINALS.json',self.index);save(self.folder/'COMPLETE_ARCHIVE.json',value)
        print(json.dumps({'status':'FULL_ORIGINALS_AND_UNCHANGED_FINAL_CENSUS_VERIFIED','label':self.label,'files':len(value['files']),'bytes':sum(r['bytes'] for r in value['files'])}));return value
def old_index():
    result={}
    for row in read(OLD/'reports/PARTIAL_ORIGINAL_RECOVERY.json')['files']:
        path=OLD/'originals'/row['path'];assert sha(path)==row['sha256'];result[row['sha256']]={'kind':'exact_retained_original_file','source':str(path),'bytes':row['bytes']}
    for name,h in read(OLD/'reports/FROZEN_SOURCES.json').items():
        path=OLD/name;assert sha(path)==h;result[h]={'kind':'exact_retained_original_file','source':str(path),'bytes':path.stat().st_size}
    return result
if __name__=='__main__':
    label=sys.argv[1]
    if label=='old':Archive('old-archive',read(R/'reports/OLD_SOURCE.json'),old_index()).run()
    else:Archive('new-archive',read(R/'reports/NEW_SOURCE.json'),{}).run()
