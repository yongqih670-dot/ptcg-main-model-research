"""Build a private copy of DM4 finite RPC with DM5-only identity and verified mounts."""
from dm5_base import *
import base64
CODE=ROOT/'ptcg_lab'
def replace(src,a,b):
    check(a in src,'Missing inherited source boundary '+a[:100])
    return src.replace(a,b)
def capsule():
    src=(CODE/'dm4_remote_capsule.py').read_text('utf8')
    src=replace(src,"root/'inputs'/'dm4'","root/'inputs'/'dm5'")
    src=replace(src,'_dm4-','_dm5-')
    src=replace(src,"model=inside(source,source/'model.pt')", """origin=inside(root,root/'jobs'/p['science_parent_run'])
        if not (origin/'DM4_RETAINED_ARCHIVE.json').is_file():raise ValueError('No original retained DM4 ACK')
        model=(inside(source_files,source_files/p['bundle_path']/'model.pt') if kind=='BC'
               else inside(origin,origin/'dm4-objects/model.pt'))""")
    start=src.index("        bundle=control/p['bundle_path']")
    end=src.index("        if kind=='BC':",start)
    src=src[:start]+"""        bundle=inside(control,control/p['bundle_path'])
        if kind!='BC':
            bundle.mkdir()
            baseline=source_files/'agents/learned/dm2-D1-top10-ppo-endpoint'
            for name,digest in p['bundle_dependencies'].items():
                before=inside(source_files,baseline/name)
                if sha(before)!=digest:raise ValueError('D1 dependencies changed: '+name)
                dst=inside(control,bundle/name);dst.parent.mkdir(parents=True,exist_ok=True)
                os.link(before,dst)
            os.link(model,bundle/'model.pt')
            for mount in p['new_fixed_mounts']:
                src=inside(control,control/mount['dependencies'])
                target=inside(control,control/mount['path'])
                target.mkdir(parents=True,exist_ok=False)
                for name,v in mount['files'].items():
                    if name=='model.pt':
                        r=mount['remote_object'];origin_job=inside(root,root/'jobs'/r['run_id'])
                        before=inside(origin_job,origin_job/r['path'])
                        if r['run_id']!=p['parent_source']['run_id']:
                            retained=read(origin_job/'DM4_RETAINED_ARCHIVE.json')
                            if not any(q['path']==r['path'] and q['sha256']==v for q in retained['objects']):
                                raise ValueError('Unsigned fixed model')
                    else:before=inside(control,src/name)
                    if sha(before)!=v:raise ValueError('Wrong new fixed input: '+name)
                    dst=inside(target,target/name);dst.parent.mkdir(parents=True,exist_ok=True)
                    os.link(before,dst)
            if not p.get('PPO_resume'):
                catalog=read(origin/'DM4_RETAINED_ARCHIVE.json')
                for r in p['initial_snapshots']:
                    before=inside(origin,origin/r['path'])
                    if r not in catalog['objects'] or sha(before)!=r['sha256']:raise ValueError('Lost DM4 snapshot')
                    dst=inside(job,job/r['path']);dst.parent.mkdir(parents=True,exist_ok=True)
                    os.link(before,dst);os.link(bundle/'deck.csv',dst.parent/'deck.csv')
""" +src[end:]
    src=replace(src,"projected=p['new_artifacts_max_bytes']","projected=sum(sum(30000000 if k=='model.pt' else 3000000 for k in m['files']) for m in p.get('new_fixed_mounts',[]))+p['new_artifacts_max_bytes']")
    src=replace(src,"if resume['point']", "if resume['point']") if "if resume['point']" in src else src
    src=replace(src,"if (resume['point']!=ready[-1]", "if (read(prior/'DM4_CONFIG.json').get('dm5_branch')!=p['dm5_branch'] or resume['point']!=ready[-1]")
    src=replace(src,"'DM4_PPO_START_RESTORE.json')","'DM4_PPO_START_RESTORE.json','DM5_BINDINGS.json','DM5_FINAL_COLD.json','DM5_RUNTIME_FAILURE.json')")
    # Include project-specific CPU archive evidence. Never change inherited originals.
    src=replace(src,"if action in ('ack','retain'):", """if action in ('ack','retain'):
        if not final or not empty:raise ValueError('Not terminal')""")
    compile(src,'controlled_capsule','exec')
    return src
def rpc(p,action,timeout=125,**kw):
    args={**p,**kw,'action':action}
    code=capsule()
    if action in ('prepare','start'):
        directory=ROOT/'runs'/p['run_id']/'sources'
        code=(directory/'capsule.py').read_text('utf8')
        args['new_sources']={k:dict(bytes=base64.b64encode((directory/k).read_bytes()).decode(),sha256=v) for k,v in p['runtime_files'].items()}
        check(all(digest(directory/k)==v for k,v in p['runtime_files'].items()) and digest(directory/'capsule.py')==p['capsule_sha256'],'immutable runtime')
    elif action not in ('data_status','data_chunk','data_finalize','idle_probe'):
        args={k:args[k] for k in ('root','project_id','parent_source','run_id','unit','identity','control_group','action','entry','offset','length','entries') if k in args}
    return ssh(code+'\nmain('+repr(args)+')\n',timeout)
def basics():
    base=load(R/'DM4_CONFIG.json')
    return {k:base[k] for k in ('root','project_id','parent_source','accepted_engineering_run')}
def stage_one(h,key):
    import dm4_stage_bc as prior
    prior.OUT=M/'supervision'/key
    compiled=h['compiled'][key]
    package,unpacked=prior.bundle(compiled)
    spec=dict(**basics(),dataset_SHA256=compiled['dataset']['sha256'],source_map_SHA256=compiled['sources']['sha256'],bundle_bytes=package.stat().st_size,unpacked_bytes=unpacked,bundle_sha256=digest(package))
    result=rpc(spec,'data_status')
    if not result.get('all_file_SHA256_verified'):
        running=hashlib.sha256()
        with package.open('rb') as stream:
            check(0<=result['offset']<=spec['bundle_bytes'],'transfer size')
            while stream.tell()<result['offset']:running.update(stream.read(min(2**20,result['offset']-stream.tell())))
            check(running.hexdigest()==result['prefix_sha256'],'transfer prefix')
            while block:=stream.read(8*2**20):
                check(time.time()+240<float(os.environ['DM3_CPU_DEADLINE']),'transfer deadline')
                start=stream.tell()-len(block)
                for attempt in range(3):
                    try:
                        result=rpc(spec,'data_chunk',offset=start,chunk=base64.b64encode(block).decode(),chunk_sha256=hashlib.sha256(block).hexdigest())
                        break
                    except subprocess.TimeoutExpired:
                        result=rpc(spec,'data_status')
                        if result['offset']==stream.tell():break
                        if result['offset']!=start or result['prefix_sha256']!=running.hexdigest() or attempt==2:raise
                running.update(block)
                check(result['offset']==stream.tell() and result['prefix_sha256']==running.hexdigest(),'transmission hash')
                save(prior.OUT/'UPLOAD_PROGRESS.json',dict(at=utcnow(),total=spec['bundle_bytes'],**result))
        result=rpc(spec,'data_finalize',timeout=210)
    check(result['all_file_SHA256_verified'] and result['dataset_SHA256']==spec['dataset_SHA256'] and result['source_map_SHA256']==spec['source_map_SHA256'] and result['bundle_sha256']==spec['bundle_sha256'],'dataset ACK')
    receipt=prior.OUT/'SERVER_ACK.json'
    if not receipt.exists():put(receipt,dict(**result,local=ref(package)))
    check(load(receipt)['bundle_sha256']==spec['bundle_sha256'],'archive')
    h.setdefault('datasets',{})[key]=ref(receipt)
    print(key,result['files'],result['bundle_bytes'],flush=True)
def stage(s,h):
    check(h['status']=='BC_staging','freeze first')
    verify(h['protocol']);verify(h['compiled_receipt'])
    for key in GROUPS:stage_one(h,key)
    h.update(status='BC_ready')
if __name__=='__main__':
    from dm5_local import controlled
    controlled('transport','engineering',7200,1,stage)
