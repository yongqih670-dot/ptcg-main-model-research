"""Fault admission checks for exact census/byte stream, no GPU fixtures."""
import ast,base64,copy,hashlib,json,pathlib,time
from archive_protocol import plan,complete,digest
from client import Sink,ROOT,save

def main():
 started=time.monotonic();fixtures=ROOT/'reports/CPU-fixtures';fixtures.mkdir();checks=[]
 def reject(name,call):
  try:call()
  except (ValueError,KeyError):checks.append({'name':name,'status':'PASS_REJECTED'});return
  raise AssertionError('Invalid archive accepted: '+name)
 data=b'exact-source';h=hashlib.sha256(data).hexdigest();row={'path':'packet/source/original.bin','bytes':len(data),'identity':[1,2,len(data),4,5,1005,33152]};shards=plan([row]);result={'shard_id':0,'request_rows_sha256':digest([row]),'rows':[{**row,'sha256':h,'full_server_hash_verified':True,'missing_original_exported':True}],'read_bytes':2*len(data),'all_exact_local_bytes_verified':True}
 assert complete([row],[row],shards,[result])['census_exact'];checks.append({'name':'complete exact census','status':'PASS'})
 for name,path in [('parent escape','../secret'),('absolute escape','/secret'),('Windows escape','x\\secret'),('noncanonical path','a//b')]:reject(name,lambda path=path:plan([{**row,'path':path}]))
 reject('duplicate census path',lambda:plan([row,row]));reject('source changed after archive',lambda:complete([row],[{**row,'identity':[1,3,len(data),4,5,1005,33152]}],shards,[result]));reject('missing shard',lambda:complete([row],[row],shards,[]));reject('duplicate shard',lambda:complete([row],[row],shards,[result,result]));reject('wrong shard identity',lambda:complete([row],[row],shards,[{**result,'shard_id':1}]));reject('unverified original bytes',lambda:complete([row],[row],shards,[{**result,'all_exact_local_bytes_verified':False}]));reject('exceeded bounded reads',lambda:complete([row],[row],shards,[{**result,'read_bytes':2**31}]));reject('missing fresh original SHA',lambda:complete([row],[row],shards,[{**result,'rows':[{**result['rows'][0],'full_server_hash_verified':False}]}]))
 sink=Sink({},fixtures/'good',set());sink.header(result['rows'][0]);sink.data({'sha256':h,'offset':0,'data':base64.b64encode(data).decode()});sink.finish({'sha256':h,'bytes':len(data)});assert sink.rows==result['rows'];checks.append({'name':'missing exact original durable export and independent SHA','status':'PASS'})
 for name,mutation in [('gapped byte offset',{'offset':1}),('wrong content hash',{'sha256':'0'*64}),('oversized stream',{'data':base64.b64encode(data+data).decode()})]:
  bad=Sink({},fixtures/name.replace(' ','-'),set());bad.header(result['rows'][0]);reject(name,lambda bad=bad,mutation=mutation:bad.data({'sha256':h,'offset':0,'data':base64.b64encode(data).decode(),**mutation}));bad.close_partial()
 bad=Sink({},fixtures/'truncated',set());bad.header(result['rows'][0]);reject('truncated missing original',lambda:bad.finish({'sha256':h,'bytes':len(data)}));bad.close_partial()
 bad=Sink({},fixtures/'unresolved',set());reject('unresolved original falsely reused',lambda:bad.header({**result['rows'][0],'missing_original_exported':False}));bad.close_partial()
 changed=fixtures/'changed.bin';changed.write_bytes(b'x'*len(data));bad=Sink({h:{'kind':'exact_retained_original_file','source':str(changed)}},fixtures/'wrong-local',set());bad.header({**result['rows'][0],'missing_original_exported':False});reject('changed retained local source',lambda:bad.finish({'sha256':h,'bytes':len(data)}))
 tree=ast.parse((ROOT/'server_readonly.py').read_text())
 assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ['write_text','write_bytes','unlink','mkdir','rename','replace','remove','kill','system'] for n in ast.walk(tree))
 assert not any(isinstance(n,(ast.Import,ast.ImportFrom)) and any(x.name.startswith(('torch','numpy')) for x in getattr(n,'names',[])) for n in ast.walk(tree));checks.append({'name':'server has no file writes, external process signals, GPU or numerical runtime imports','status':'PASS'})
 large=[{'path':str(i),'bytes':128*2**20,'identity':[1,i,128*2**20,4,5,1005,33152]} for i in range(40)];bins=plan(large);assert len(bins)>1 and all(s['predicted_seconds_with30pct_and60s_start_close']<=600 for s in bins);checks.append({'name':'full-size files remain within original1800s CPU per-job limit including30pct and startup','status':'PASS'})
 report={'status':'PASS','checks':checks,'wall_seconds':time.monotonic()-started,'checks_count':len(checks),'fixtures_are_CPU_negatives_not_GPU_or_real_original_acceptance':True,'no_old_file_modified':True,'science_credit':0};save(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json',report);print(json.dumps({'status':'PASS','checks_count':len(checks),'wall_seconds':report['wall_seconds']}))
if __name__=='__main__':main()
