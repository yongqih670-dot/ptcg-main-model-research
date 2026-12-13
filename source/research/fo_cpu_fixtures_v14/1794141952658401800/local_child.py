import base64,json,os,sys,time
P=json.loads(sys.stdin.readline());mode=sys.argv[1];reference=json.load(open(sys.argv[2],encoding='utf-8'))
def emit(event,**k):print(json.dumps(dict(event=event,**k)),flush=True)
emit('READY',pid=os.getpid(),start_ticks='local-fixture',nonce=P['nonce'],uid=1005,cores=1,CUDA_VISIBLE_DEVICES='',server_files_written=0)
if mode=='native-failure':sys.exit(19)
if mode=='disconnect':os._exit(255)
if mode=='timeout':time.sleep(2)
if mode=='truncated-wire':sys.stdout.write('{');sys.stdout.flush();sys.exit(0)
if P['action']=='census' and mode!='early-success':
 for case,row in reference['inventories'].items():emit('CENSUS',case=case,manifest_sha256=row['manifest_sha256'],rows=row['rows'])
if P['action']=='shard':
 import hashlib
 data=b'exact-local-original';h=hashlib.sha256(data).hexdigest();row=dict(P['rows'][0],sha256=h,full_server_hash_verified=True,missing_original_exported=True);emit('FILE',**row)
 emit('DATA',sha256=h,offset=1 if mode=='primary-plus-cleanup-failure' else 0,data=base64.b64encode(data[:3] if mode=='truncated-original' else data).decode())
 emit('FILE_END',sha256=h,bytes=len(data));emit('SHARD_COMPLETE',case=P['source']['case'],shard_id=P['shard_id'],request_rows_sha256=P['request_rows_sha256'],rows=[row],read_bytes=2*len(data))
if mode!='missing-terminal':emit('TERMINAL',pid=os.getpid(),start_ticks='local-fixture',nonce='wrong' if mode=='wrong-terminal' else P['nonce'],exitcode=0,server_files_written=0)
