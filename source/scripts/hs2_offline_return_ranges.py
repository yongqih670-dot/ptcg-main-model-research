"""Four bounded 1MiB/s streams for the immutable post-offline return package."""
from pathlib import Path
import concurrent.futures,hashlib,json,os,psutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from hs2_offline_return import RETURN,rpc,archive
from pb2_remote_transport import render
from ptcg_ssh_transfer import approved_ssh_command
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def main():
    pkg=read_json(RETURN/'PACKAGE.json');target=RETURN/'server-return.zip'
    old=psutil.Process(21660)
    assert abs(old.create_time()-1794916850.7761405)<.001 and old.cmdline()[-2:]==['scripts/hs2_offline_return.py','archive']
    children=old.children();assert len(children)==1 and children[0].pid==44480 and children[0].name().lower()=='ssh.exe'
    evidence={'at':utcnow(),'old_read_only_transfer_PID':old.pid,'old_created':old.create_time(),'child':children[0].pid,'reason':'Same immutable archive, finite four-stream return under unchanged aggregate4MiB/s cap; original prefix retained','no_training_or_service_stopped':True}
    old.terminate();old.wait(10)
    if children[0].is_running():children[0].terminate();children[0].wait(10)
    atomic_json(RETURN/'TRANSFER_TRANSPORT_SWITCH.json',evidence)
    start=target.stat().st_size;assert start<pkg['bytes'];prefix=sha256(target)
    ranges=[];n=4
    for i in range(n):ranges.append({'offset':start+(pkg['bytes']-start)*i//n,'end':start+(pkg['bytes']-start)*(i+1)//n,'index':i})
    bindings=rpc(render('''import pathlib,hashlib,json
p=pathlib.Path(PKG['remote']);assert p.resolve()==p and p.stat().st_uid==1005 and p.stat().st_size==PKG['bytes']
with p.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==PKG['sha256']
with p.open('rb') as f:assert hashlib.sha256(f.read(START)).hexdigest()==PREFIX
out=[]
with p.open('rb') as f:
 for r in RANGES:
  f.seek(r['offset']);h=hashlib.sha256();remaining=r['end']-r['offset']
  while remaining:
   b=f.read(min(2**20,remaining));assert b;h.update(b);remaining-=len(b)
  out.append(dict(r,sha256=h.hexdigest()))
print(json.dumps(out))
''',PKG=pkg,START=start,PREFIX=prefix,RANGES=ranges),90)
    atomic_json(RETURN/'RANGE_BINDINGS.json',{'at':utcnow(),'prefix_bytes':start,'prefix_sha256':prefix,'ranges':bindings,'package':pkg})
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');began=time.monotonic();deadline=time.time()+5400
    def one(r):
        path=RETURN/('range-'+str(r['index'])+'.bin');assert not path.exists()
        code=render('''import pathlib,sys,time,signal,os
signal.alarm(1800);p=pathlib.Path(PKG['remote']);assert p.resolve()==p and p.stat().st_uid==os.getuid()==1005 and p.stat().st_size==PKG['bytes']
started=time.monotonic();sent=0
with p.open('rb') as f:
 f.seek(R['offset']);remaining=R['end']-R['offset']
 while remaining:
  b=f.read(min(65536,remaining));assert b;sys.stdout.buffer.write(b);sys.stdout.buffer.flush();remaining-=len(b);sent+=len(b)
  delay=sent/1048576-(time.monotonic()-started)
  if delay>0:time.sleep(min(1,delay))
''',PKG=pkg,R=r)
        with path.open('xb') as out,(RETURN/('range-'+str(r['index'])+'.stderr.log')).open('wb') as err:
            child=subprocess.Popen(approved_ssh_command(config),cwd=ROOT,stdin=subprocess.PIPE,stdout=out,stderr=err)
            try:
                child.stdin.write(code.encode());child.stdin.close();child.wait(timeout=1800)
                assert child.returncode==0
            finally:
                if child.poll() is None:child.kill();child.wait(10)
        assert path.stat().st_size==r['end']-r['offset'] and sha256(path)==r['sha256']
        return r['index']
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        pending=[pool.submit(one,r) for r in bindings]
        while not all(f.done() for f in pending):
            received=sum((RETURN/('range-'+str(i)+'.bin')).stat().st_size if (RETURN/('range-'+str(i)+'.bin')).exists() else 0 for i in range(4))
            atomic_json(RETURN/'RANGE_PROGRESS.json',{'at':utcnow(),'received_bytes':received+start,'target_bytes':pkg['bytes'],'elapsed_seconds':time.monotonic()-began,'aggregate_rate_cap_bytes_per_second':4*2**20})
            assert time.time()<deadline;time.sleep(2)
        for f in pending:f.result()
    with target.open('ab') as out:
        for i in range(4):
            with (RETURN/('range-'+str(i)+'.bin')).open('rb') as source:
                import shutil;shutil.copyfileobj(source,out)
        out.flush();os.fsync(out.fileno())
    assert target.stat().st_size==pkg['bytes'] and sha256(target)==pkg['sha256']
    atomic_json(RETURN/'RANGE_TRANSFER_COMPLETE.json',{'at':utcnow(),'seconds':time.monotonic()-began,'package':pkg,'all_four_ranges_and_original_prefix_SHA_verified':True,'aggregate_rate_cap_bytes_per_second':4*2**20})
    archive()

if __name__=='__main__':main()
