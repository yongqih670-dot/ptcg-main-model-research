from common import *
def main():
    code=(OLD/'archive_server.py').read_text(encoding='utf-8')
    begin=code.index('def source(spec):');end=code.index('def chunks(p):',begin)
    code=code[:begin]+'''def source(spec):
    assert spec==Q['fixed_source']
    name=spec['case'];assert name=='monitor-v18-20261108T235356Z-15ed1c65ab'
    p=ROOT/'engineering'/name;assert p.resolve()==p and not p.is_symlink() and p.stat().st_uid==1005
    assert hashlib.sha256(path_at(p,'manifest.json').read_bytes()).hexdigest()==spec['manifest_sha256']
    for kind in ['CPU','GPU']:
        ticket=json.loads(path_at(p,'ticket-'+kind+'.json').read_text())
        assert ticket['case']==name and ticket['manifest_sha256']==spec['manifest_sha256'] and ticket['science_credit']==0
        previous=json.loads(path_at(p,'result-'+kind+'.json').read_text())
        assert previous['returncode']==0 and previous['final']['MainPID']=='0' and previous['independently_empty_original_cgroup']
        group=pathlib.Path('/sys/fs/cgroup')/previous['initial']['ControlGroup'].lstrip('/')
        if group.exists():assert not any(f.read_text().split() for f in group.rglob('cgroup.procs'))
    return p

'''+code[end:]
    code=code.replace("while START+READ/(4*2**20)>time.monotonic():time.sleep(min(.02,START+READ/(4*2**20)-time.monotonic()));guard()", """target=START+READ/(4*2**20)
            while True:
                delay=target-time.monotonic()
                if delay<=0:break
                time.sleep(min(.05,delay));guard()""")
    code=code.replace("if Q['action']=='census':", "if Q['action']=='probe':\n    emit('PROBE',status='READ_ONLY_REQUEST_ACCEPTED',source=Q['source'],nonce=Q['nonce'],server_files_written=0)\nelif Q['action']=='census':")
    (R/'archive_server.py').write_text(code,encoding='utf-8')
    # Bounded gzip/raw checks and exact stronger-census completion remain reused.
    text=(OLD/'archive_link.py').read_text(encoding='utf-8');start=text.index('def unpack(');end=text.index('class Archive:',start)
    (R/'sink.py').write_text('from common import *\nimport base64,zlib\nfrom accepted_client import Sink\n'+text[start:end],encoding='utf-8')
    save(R/'reports/SERVER_SOURCE_ADOPTION.json',{'base_source_sha256':sha(OLD/'archive_server.py'),'new_source_sha256':sha(R/'archive_server.py'),
      'delta':['Reuse original completed GPU/CPU receipts and empty original cgroup; no systemctlGPU/nvidia/CUDA query.','Restrict source to exact original V18 case/manifest.','Add small probe action.','Use already accepted single-delay rate-limit loop.'],
      'server_files_written':0,'new_services':0,'GPU_work':0})
    print(json.dumps({'source_prepared':True,'server_code_sha256':sha(R/'archive_server.py')}))
if __name__=='__main__':main()
