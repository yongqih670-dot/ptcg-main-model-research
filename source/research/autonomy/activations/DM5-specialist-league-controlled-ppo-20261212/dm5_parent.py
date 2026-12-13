"""CPU-only, bounded audit of both retained DM4 science archives."""
from dm5_base import *
PROBE=r'''
import os,json,sys,subprocess,hashlib,shutil,time,resource
from pathlib import Path
root=Path(args['root'])
assert root.resolve()==root and root.stat().st_uid==os.getuid()
sys.path.insert(0,str(root/'jobs'/args['run']/'control'))
from ptcg_lab.server_workspace import owned_root,inside,observed_bytes
from ptcg_lab.storage_profile import load as profile
from ptcg_lab import systemd_job as sd
root=owned_root(root,args['project_id'])
def running():
 return subprocess.check_output(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--plain','--no-legend','ptcg-hybrid-*'],env=sd.user_manager_environment(),timeout=15,text=True).strip()
assert not running()
def sha(path):
 with path.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
free=shutil.disk_usage(root).free
assert free>=20*2**30
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
verified={}
for run,expect in args['catalogs'].items():
 job=inside(root,root/'jobs'/run)
 receipt=read(job/'DM4_RETAINED_ARCHIVE.json'); index=read(job/'DM4_OBJECT_INDEX.json')
 assert receipt==expect and receipt['run_id']==run and receipt['objects']==index['objects'] and receipt['file_and_full_SHA256_verified'] and receipt['original_objects_retained']
 props=sd.inspect_service(receipt['identity']['unit'])
 if props.get('LoadState')=='loaded' and boot==receipt['identity']['host_boot_id']:
  assert sd.terminal(props) and sd.identity(props,boot)==receipt['identity']
 for item in receipt['objects']:
  path=inside(job,job/item['path'])
  assert path.stat().st_uid==os.getuid() and path.stat().st_size==item['bytes'] and sha(path)==item['sha256'],str(path)
 verified[run]={'count':len(receipt['objects']),'bytes':sum(v['bytes'] for v in receipt['objects']),'full_verified':True,'retained_ack':True,'local_full_bytes':receipt['full_local_archive_ACK'],'directory':str(job)}
job=root/'jobs'/args['run']
used,retained,_=observed_bytes(root,profile(root),completion_cache=True,dm3_census=True)
inner=r"""
import sys,json,torch,os,hashlib
from pathlib import Path
p=json.loads(sys.stdin.read());job=Path(p['job'])
sys.path.insert(0,str(job/'control'))
from ptcg_lab.dm4_checkpoint import load_checkpoint,verified,semantic_digest
torch.set_num_threads(1)
result=p['result'];points=p['points']; proof=[]
for point in points:
 raw=load_checkpoint(job,point);state=raw['state']
 assert raw['generation']==point['generation'] and raw['run_id']==job.name
 assert [state[k] for k in ('version','cursor','complete_BO3','unique','partial','pending_objects')]==[110,3670,3003,766713,None,[]]
 assert len(state['updates'])==90 and len(state['history'])==91 and state['sample_rng'] and state['legacy_sampler_rng'] is not None
 assert raw['optimizer']['state'] and raw['rng']
 proof.append({'raw':raw['semantic_sha256'],'components':{k:semantic_digest(raw[k]) for k in ('model','optimizer','rng','state')},'generation':point['generation']})
assert proof[0]['components']==proof[1]['components']
assert semantic_digest(torch.load(verified(job,result['endpoint']),map_location='cpu',weights_only=True))==proof[-1]['components']['model']
hist=[]
for n,(entry,ref) in enumerate(zip(state['history'],result['history_models']),20):
 assert entry['version']==n and dict(entry['model'],kind='snapshot')==ref and entry['actor']['model_sha256']==ref['sha256']
 src=verified(job,ref)
 assert src.parent==job/'control'/entry['actor']['path']
 cards=sorted(map(int,(src.parent/'deck.csv').read_text(encoding='utf-8-sig').split()))
 assert len(cards)==60 and hashlib.sha256(json.dumps(cards,separators=(',',':')).encode()).hexdigest()==p['deck']
 hist.append({'version':n,'ref':ref,'semantic_sha256':semantic_digest(torch.load(src,map_location='cpu',weights_only=True))})
print(json.dumps({'full_state':proof,'history':hist,'optimizer_entries':len(raw['optimizer']['state']),'rng_keys':list(raw['rng']),'sampler':{k:semantic_digest(state[k]) for k in ('legacy_sampler_rng','sample_rng')},'state_keys':list(state)}))
"""
env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
cmd=[str(root/'.venv/bin/python'),'-B','-I','-c',inner]
q=subprocess.run(cmd,input=json.dumps(dict(job=str(job),points=args['points'],result=args['result'],deck=args['deck'])),text=True,env=env,capture_output=True,timeout=240)
if q.returncode:raise RuntimeError(q.stderr[-1500:])
print(json.dumps({'checks':json.loads(q.stdout),'archives':verified,'active':running(),'free':free,'logical':used,'retained':retained,'boot':boot,'checked_unix':time.time()}))
'''
def run():
    s=idle();h=phase(s);check(h['status']=='binding_parent','state')
    budgetcheck(s,cpu=.5,raw=1)
    files=[ROOT/'runs/20261211T133536Z_dm4-ppo-03_b49c22/remote-results',R]
    catalogs={f.parent.name:load(f/'DM4_RETAINED_ARCHIVE.json') for f in files}
    for f in files:
        term=load(f.parent/'remote-terminal.json')
        check(term['empty_cgroup'] and term['identity']==catalogs[f.parent.name]['identity'],'previous segment')
    request=load(R/'DM4_CONFIG.json');res=load(R/'DM4_PPO_RESULT.json');points=load(R/'DM4_OBJECT_INDEX.json')['recovery_points']
    req=dict(root=REMOTE,project_id=request['project_id'],run=RUN,catalogs=catalogs,points=points,deck=D1,result={k:res[k] for k in ('history_models','endpoint')})
    began=time.monotonic()
    run='parent-audit-%02d'%(1+len(h['engineering_run_ids']))
    h['engineering_run_ids'].append(run);s['budget_used']['executed_research_experiments']+=1
    publish(s,'Finite read-only DM4 parent SHA and semantic CPU audit, no science allowed.')
    row={'at':utcnow(),'run':run,'source':ref(Path(__file__)),'kind':'engineering','raw':1,'deadline_seconds':600}
    try:
        report=ssh('args='+repr(req)+'\n'+PROBE,timeout=600)
        check(not report['active'] and len(report['checks']['history'])==91,'other work or missing history')
        row['binding']=put(M/'PARENT_FULL_STATE_BINDING.json',dict(at=utcnow(),**report,run_id=RUN,source=ref(R/'DM4_PPO_RESULT.json'),points=points,model_sha256=MODEL,
            exact_deck_sha256=D1,archive_receipts=[ref(x/'DM4_RETAINED_ARCHIVE.json') for x in files],historical_spec_excluded=True,
            lineage=dict(version=110,cursor=3670,BO3=3003,unique=766713),new_branch_counts=[0,0]))
        h.update(parent=row['binding'],status='freezing')
        print(row['binding'],report['archives'],report['checks']['full_state'],report['checks']['rng_keys'],report['free']/GIB,report['logical']/GIB)
    except BaseException as ex:
        row['error']=str(ex)[-2000:];raise
    finally:
        row['CPU_seconds']=time.monotonic()-began
        s['budget_used']['cpu_job_wall_hours']+=row['CPU_seconds']/3600
        h.setdefault('receipts',[]).append(put(M/(run+'.json'),row))
        publish(s,'Freeze independent panel and complete DM5 protocol.' if 'binding' in row else 'Resolve parent audit before admission.')
if __name__=='__main__':
    with exclusive(LOCK):run()
