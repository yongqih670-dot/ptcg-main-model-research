"""Single bounded forensic-only lossless export after failed aggregate SSH.

No task/worker rerun, no server write. Raw originals and first failed wire remain.
"""
import base64,gzip,hashlib,json,pathlib,shlex,subprocess,time
R=pathlib.Path(__file__).resolve().parent
CODE=r'''
import base64,gzip,hashlib,json,os,pathlib,resource,signal,subprocess,sys,time
signal.alarm(150);resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
P=json.loads(sys.stdin.readline(10000));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
case=P['case'];assert case.startswith('monitor-v17-') and '/' not in case and '..' not in case
folder=root/'engineering'/case;assert folder.resolve()==folder and folder.stat().st_uid==1005
terminals={}
for kind in ('CPU','GPU'):
 ticket=json.loads((folder/('ticket-'+kind+'.json')).read_text());assert ticket['case']==case and ticket['manifest_sha256']==P['manifest_sha256']
 unit=ticket['unit'];assert unit=='ptcg-monitor-v17-'+case[-10:]+'-'+kind.lower()+'.service'
 q=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID,Result,ExecMainStatus'],capture_output=True,text=True,timeout=3,check=True)
 props=dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s);assert props['MainPID']=='0' and not props['ControlGroup'];terminals[kind]=props
def identity(p):
 s=p.stat();return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode]
paths=sorted(p for p in folder.rglob('*') if p.is_file());first=[(p.relative_to(folder).as_posix(),identity(p)) for p in paths]
assert sum(x[1][2] for x in first)<=64*2**20
files=[];read_started=time.monotonic();read_bytes=0
for p in paths:
 assert not p.is_symlink() and p.stat().st_uid==1005
 before=identity(p);data=p.read_bytes();read_bytes+=len(data)
 pause=read_bytes/(4*2**20)-(time.monotonic()-read_started)
 if pause>0:time.sleep(pause)
 packed=gzip.compress(data,compresslevel=3,mtime=0);assert identity(p)==before
 files.append({'path':p.relative_to(folder).as_posix(),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'identity':before,
   'gzip_bytes':len(packed),'gzip_sha256':hashlib.sha256(packed).hexdigest(),'data':base64.b64encode(packed).decode()})
final=[]
for p in sorted(p for p in folder.rglob('*') if p.is_file()):
 before=identity(p);data=p.read_bytes();assert identity(p)==before
 final.append({'path':p.relative_to(folder).as_posix(),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'identity':before})
assert final==[{k:v for k,v in r.items() if k not in ('data','gzip_bytes','gzip_sha256')} for r in files]
assert [(r['path'],r['identity']) for r in final]==first
print(json.dumps({'files':files,'final_census':final,'total_bytes':sum(r['bytes'] for r in files),'server_originals_retained':True,'server_files_written':0,'terminals':terminals},separators=(',',':')),flush=True)
'''
def main():
    started=time.monotonic();files=list((R/'reports').glob('CPU-*.json'))
    paid=sum(json.loads(p.read_text(encoding='utf-8')).get('seconds',0) for p in files)
    assert paid+200+200<=1800,'Forensic support and final seal must fit original component CPU cap'
    assert not (R/'reports/COMPRESSED_ARCHIVE_ATTEMPT.json').exists()
    (R/'reports/COMPRESSED_ARCHIVE_ATTEMPT.json').write_text(json.dumps({'one_forensic_support_attempt':True,'maximum_seconds':180,'no_GPU_rerun':True,'prior_failed_wire_and_fee_retained':True}),encoding='utf-8')
    payload={'case':json.loads((R/'reports/CASE.json').read_text())['case'],'manifest_sha256':json.loads((R/'reports/deploy-result.json').read_text())['manifest_sha256']}
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        with (R/'reports/compressed-wire.stdout').open('xb') as out,(R/'reports/compressed-wire.stderr').open('xb') as err:
            q=subprocess.run(cmd,input=(json.dumps(payload)+'\n').encode(),stdout=out,stderr=err,timeout=180)
        if q.returncode:raise RuntimeError('Bounded forensic support failed; no automatic reattempt '+str(q.returncode))
        value=json.loads((R/'reports/compressed-wire.stdout').read_text(encoding='utf-8'));folder=R/'originals';folder.mkdir()
        catalog=[]
        for row in value['files']:
            rel=pathlib.PurePosixPath(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
            packed=base64.b64decode(row['data'],validate=True);assert len(packed)==row['gzip_bytes'] and hashlib.sha256(packed).hexdigest()==row['gzip_sha256']
            data=gzip.decompress(packed);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
            path=folder/str(rel);path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f:f.write(data);f.flush();__import__('os').fsync(f.fileno())
            assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
            catalog.append({k:v for k,v in row.items() if k not in ['data','gzip_bytes','gzip_sha256']})
        assert catalog==value['final_census']
        value={k:v for k,v in value.items() if k!='files'};value['all_local_originals_independently_hashed']=True
        value['lossless_transport_only_raw_bytes_and_SHA_unchanged']=True
        (R/'reports/archive-result.json').write_text(json.dumps(value,indent=2),encoding='utf-8')
        print(json.dumps({'status':'ALL_ORIGINALS_SEALED_FAILED_GPU_NOT_RECLASSIFIED','files':len(catalog),'raw_bytes':value['total_bytes'],'wire_bytes':(R/'reports/compressed-wire.stdout').stat().st_size,'terminals':value['terminals']}))
    finally:(R/'reports/CPU-compressed-forensic-archive.json').write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-started,'method':'Actual bounded read-only lossless forensic export plus local raw hashes and unchanged final census; original aggregate transport failure separately retained'}),encoding='utf-8')
if __name__=='__main__':main()
