"""Actual CUDA delta fixture; original Transformer code, small synthetic inputs.

This is NOT native sampling or a production-checkpoint acceptance. Both A/B
math paths, actual CUDA Adam, NativeCheckpoints and two fresh-process restores
are exercised. No engine samples or scientific decision credit are produced.
"""
import argparse,copy,hashlib,importlib,json,os,subprocess,sys,time,types,random,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent;TICKET=json.loads((ROOT.parent/'ticket.json').read_text())
sys.path.insert(0,str(ROOT));os.environ['CUDA_VISIBLE_DEVICES']=str(TICKET['GPU_index'])
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np
import torch
torch.set_num_threads(1);torch.set_num_interop_threads(1)
random.seed(892);np.random.seed(892);torch.manual_seed(892)
torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
torch.set_float32_matmul_precision('highest')

def bind(variant):
    pkg=types.ModuleType('ptcg_lab');pkg.__path__=[str(ROOT/variant/'ptcg_lab')];sys.modules['ptcg_lab']=pkg
    return (importlib.import_module('ptcg_lab.tr17_rl_core'),importlib.import_module('ptcg_lab.tr17_transaction'),
            importlib.import_module('ptcg_lab.framework_v2_training'))

def model(core,arm,enabled):
    from fixture_actor import model as module,buffers as b,cards
    # Only fixture static tables/text and model width differ from a production
    # actor. All inherited model/SDPA/zone/GRU/PPO code is the accepted source.
    module.build_tables=lambda:(np.zeros((b.N_CARDS,58),np.float32),np.zeros((b.N_CARDS,4),np.int64),
                               np.zeros((b.N_CARDS,2),np.int64),np.zeros((b.N_ATTACKS,15),np.float32))
    module.load_text_tables=lambda:(np.zeros((b.N_CARDS,128),np.float32),np.zeros((b.N_ATTACKS,64),np.float32),np.zeros((cards.N_SKILLS,64),np.float32))
    torch.manual_seed(892)
    net=module.PTCGTransformer(d=16,layers=1,heads=8,ffn=32,d_c=16,d_a=8,critic='blind').eval()
    for name,p in net.named_parameters():
        if name.startswith(core.UNUSED):p.requires_grad_(False)
    if arm=='B':
        from ptcg_lab.tr17_policy_extensions import ZoneMemoryPolicy
        net=ZoneMemoryPolicy(net,b,dict(zone_readout=True,memory_size=8,heads=4)).eval()
    if enabled:
        from ptcg_lab.tr17_candidate_switches import install_model,NAMES
        install_model(net,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
    return net,b

class Features:
    def __init__(self,b):self.b=b
    def make(self,obs,tracker,forced,picked):
        b=self.b;n=len(obs['select']['option']);rows=[];maps=[]
        for start in range(0,n,b.STOP):
            row=np.zeros(b.OBS_SIZE,np.float32)
            ti=row[slice(*b.OFFSETS['tok_int'])].reshape(b.MAX_TOKENS,b.TOK_INT)
            ti[:4,0]=[1,2,3,4];ti[:4,1]=[1,3,5,7];ti[:4,2]=[1,2,1,1]
            oi=row[slice(*b.OFFSETS['opt_int'])].reshape(b.MAX_OPTIONS,b.OPT_INT)
            count=min(b.STOP,n-start);oi[:count,3]=np.arange(start+1,start+count+1);oi[:count,1]=1;oi[:count,2]=2
            mask=row[slice(*b.OFFSETS['opt_mask'])];mask[:count]=[start+j not in picked for j in range(count)];mask[b.STOP]=len(picked)>=obs['select']['minCount']
            mapping=np.full(b.MAX_OPTIONS,-1,np.int32);mapping[:count]=range(start,start+count);mapping[b.STOP]=n
            rows.append(row);maps.append(mapping)
        return np.stack(rows),np.stack(maps)

def live():
    path=Path('/sys/fs/cgroup')/Path(Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
    limits={n:(path/n).read_text().strip() if (path/n).exists() else None for n in ('memory.max','cpu.max','pids.max')}
    if int(limits['memory.max'])!=TICKET['memory_max_bytes'] or limits['cpu.max'].split()[0]=='max':raise RuntimeError('Actual cgroup limits differ')
    if int(limits['cpu.max'].split()[0])>int(limits['cpu.max'].split()[1]):raise RuntimeError('CPU quota above one core')
    return {'path':str(path),'limits':limits,'invocation':os.environ.get('INVOCATION_ID'),'CPU_affinity':sorted(os.sched_getaffinity(0))}

def guard():
    if time.time()>TICKET['deadline_unix']-15:raise TimeoutError('Finite GPU engineering deadline')
    apps=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True)
    owned=0
    for line in apps.stdout.splitlines():
        fields=[p.strip() for p in line.split(',')]
        if fields[0]!=TICKET['GPU_uuid']:continue
        pid=int(fields[1])
        try:cgroup=Path('/proc')/str(pid)/'cgroup';identity=cgroup.read_text()
        except FileNotFoundError:continue
        if TICKET['unit'] not in identity:raise RuntimeError('Foreign CUDA user arrived; stop this disposable case')
        owned+=int(fields[2])
    if owned>10240 or (torch.cuda.is_initialized() and torch.cuda.max_memory_allocated()>10*2**30):raise RuntimeError('Original10GiB GPU share exceeded')

def cpu(value):
    if torch.is_tensor(value):return value.detach().cpu().clone()
    if isinstance(value,np.ndarray):return value.copy()
    if isinstance(value,dict):return {k:cpu(v) for k,v in value.items()}
    if isinstance(value,list):return [cpu(v) for v in value]
    if isinstance(value,tuple):return tuple(cpu(v) for v in value)
    return value

def error(a,b):
    if torch.is_tensor(a):
        if a.shape!=b.shape or a.dtype!=b.dtype:raise ValueError('Tensor schema differs')
        if a.is_floating_point():
            if not torch.isfinite(a).all() or not torch.isfinite(b).all():raise ValueError('Nonfinite state')
            return float((a.double()-b.double()).abs().max()) if a.numel() else 0.
        if not torch.equal(a,b):raise ValueError('Exact integer/RNG tensor differs')
        return 0.
    if isinstance(a,np.ndarray):
        if not np.array_equal(a,b):raise ValueError('Exact NumPy state differs')
        return 0.
    if isinstance(a,dict):
        if a.keys()!=b.keys():raise ValueError('State keys differ')
        return max((error(a[k],b[k]) for k in a),default=0.)
    if isinstance(a,(list,tuple)):
        if type(a)!=type(b) or len(a)!=len(b):raise ValueError('Sequence schema differs')
        return max((error(x,y) for x,y in zip(a,b)),default=0.)
    if isinstance(a,float):
        if not math.isfinite(a) or not math.isfinite(b):raise ValueError('Nonfinite scalar')
        return abs(a-b)
    if a!=b:raise ValueError('Exact scalar state differs')
    return 0.

def step(core,tx,net,opt,ds,cursor,stop):
    guard();chosen=tx.next_batch(cursor,2)
    metrics=core.ppo_step(net,opt,[ds[i] for i in chosen],cursor['advantages'][chosen],cursor['returns'][chosen],stop,
        clip=.2,entropy_coef=.01,value_coef=.5,max_grad_norm=.5,target_kl=None,normalize_advantages=False)
    tx.acknowledge(cursor,chosen,metrics,2,len(ds))
    torch.cuda.synchronize()
    base=net.base if hasattr(net,'base') else net
    grad=base.blocks[0].qkv.weight.grad
    if grad is None or not float(grad.abs().sum()):raise RuntimeError('Original inherited CUDA qkv leaf did not receive gradient')
    return {'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'RNG':cpu(core.rng_state()),'cursor':cpu(cursor),'metrics':metrics}

def cold(args,core,tx,backend_class):
    from ptcg_lab.io import read_json
    case=Path(args.case);profile=read_json(case/'profile.json');backend=backend_class(case,1,profile,capacity_root=case,hard_bytes=2**30)
    saved,point=backend.restore(args.point)
    expected_hash=saved.pop('state_semantic_sha256')
    from ptcg_lab.framework_v2_training import semantic_digest
    if semantic_digest(saved)!=expected_hash:raise RuntimeError('Full cold semantic restore differs')
    net,b=model(core,args.arm,args.variant=='candidate');net.to('cuda')
    if args.variant=='candidate':
        from ptcg_lab.tr17_candidate_switches import install_model,NAMES
        install_model(net,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
    opt=core.optimizer_for(net,1e-5,1e-4);net.load_state_dict(saved['model']);opt.load_state_dict(saved['optimizer']);core.restore_rng(saved['rng'])
    tx.validate(saved['partial_ppo'],len(saved['fixture_decisions']),2,decisions=saved['fixture_decisions'])
    before=cpu(core.rng_state())
    if error(before,cpu(saved['rng']))!=0:raise RuntimeError('All CUDA/CPU RNG not exact')
    actual=step(core,tx,net,opt,saved['fixture_decisions'],saved['partial_ppo'],b.STOP)
    expected=torch.load(case/f'expected-{args.point}.pt',map_location='cpu',weights_only=False)
    delta=error(expected,actual)
    if delta>5e-6:raise RuntimeError('Frozen cold-next-step5e-6 gate exceeded: '+str(delta))
    result={'point':args.point,'commit_id':point['commit_id'],'semantic_exact':True,'all_RNG_exact':True,'next_step_max_error':delta,
            'live':live(),'science_credit':0}
    (case/f'cold-{args.point}.json').write_text(json.dumps(result,indent=2));backend.close()

def main_case(args,core,tx,backend_class):
    from ptcg_lab.io import atomic_json,sha256
    from ptcg_lab.archive_prefix import canonical_hash
    from ptcg_lab.archive_state import initial_state
    from ptcg_lab.archive_ack import receive_object,validate_ack
    from ptcg_lab.framework_v2_training import semantic_digest
    from ptcg_lab.tr17_checkpoint_reserve import CheckpointReserve
    net,b=model(core,args.arm,False);ds=[]
    for game in range(2):
        tracker=types.SimpleNamespace()
        for i in range(2):
            obs={'select':{'option':list(range(70)),'minCount':1,'maxCount':2}}
            _,d=core.choose_decision(net,Features(b),obs,tracker,0,greedy=True)
            d.update(terminal=i==1,reward=float(i==1),series_id=game,round=1,learner_seat=game%2,policy_version=0,decision_namespace='engineering-fixture-'+args.arm)
            ds.append(d)
    with torch.no_grad():reference=cpu(core.evaluate_decisions(net,ds,b.STOP))
    net.to('cuda');torch.cuda.set_per_process_memory_fraction(10*2**30/torch.cuda.get_device_properties(0).total_memory)
    if args.variant=='candidate':
        from ptcg_lab.tr17_candidate_switches import install_model,NAMES
        install_model(net,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
    if args.arm=='B':core.audit_recurrent_rollout(net,ds,b.STOP,tolerance=1e-4)
    with torch.no_grad():actual=cpu(core.evaluate_decisions(net,ds,b.STOP))
    parity=max(float((x-y).abs().max()) for x,y in zip(reference,actual))
    if parity>1e-4:raise RuntimeError('Original1e-4 full fixture logp/value/entropy parity exceeded')
    opt=core.optimizer_for(net,1e-5,1e-4);adv,ret=core.gae(ds,1,1);adv=(adv-adv.mean())/(adv.std()+1e-8);cursor=tx.begin(ds,adv,ret,2)
    case=ROOT/'gpu-results'/(args.variant+'-'+args.arm);case.mkdir(parents=True)
    profile={'schema':'framework_v2_reliable_checkpoint_v1','maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':240,'trigger_after_seconds':560,'semantics':'completed_commit_to_completed_commit'}
    atomic_json(case/'profile.json',profile)
    prefix={'schema_version':1,'origin_run_id':case.name,'checkpoint':{'sha256':'a'*64,'version':0,'trained_decisions':0,'next_series_id':0},
        'consumed':[],'tail':[],'consumed_records_root':canonical_hash([]),'consumed_fixed_statistics':{},'full_fixed_statistics':{}}
    atomic_json(case/'archive-prefix.json',prefix);spec={'prefix_path':'archive-prefix.json','prefix_sha256':sha256(case/'archive-prefix.json'),'initial_checkpoint_sha256':'a'*64}
    state=initial_state(prefix,spec['prefix_sha256']);backend=backend_class(case,1,profile,capacity_root=case,hard_bytes=2**30)
    backend._candidate_reference_plan=args.variant=='candidate';acks=[];reserve=CheckpointReserve();expected=[]
    sampler=torch.Generator().manual_seed(92)
    for index in (1,2):
        result=step(core,tx,net,opt,ds,cursor,b.STOP)
        value={'model':net.state_dict(),'optimizer':opt.state_dict(),'rng':core.rng_state(),'CPU_sampler_rng':sampler.get_state(),
            'version':0,'trained_decisions':0,'next_series_id':0,'updates':[],'unique_PPO_trained_decisions':0,'partial_ppo':cursor,
            'fixture_decisions':ds,'archive_state':state,'archive_origin_prefix_sha256':spec['prefix_sha256']}
        began=time.monotonic();commit=backend.save(value,spec,{'snapshots':[]},model_revision=index);reserve.observe(time.monotonic()-began)
        for sequence,ref in enumerate(commit['archive_references']):
            p=case/ref['path'];data=p.read_bytes()
            ack=receive_object(case/'archive-ACKs',case.name,1,index*1000+sequence,ref['path'],ref['sha256'],ref['bytes'],[data])
            validate_ack(ack,case.name,1,ref['path'],ref['sha256'],ref['bytes'],index*1000+sequence);acks.append(ack)
        saved,_=backend.restore();digest=saved.pop('state_semantic_sha256')
        if semantic_digest(saved)!=digest:raise RuntimeError('Warm full semantic restore differs')
        probe_cursor=copy.deepcopy(saved['partial_ppo']);warm=step(core,tx,net,opt,ds,probe_cursor,b.STOP)
        point_index=index-3
        torch.save(warm,case/f'expected-{point_index}.pt')
        net.load_state_dict(saved['model']);opt.load_state_dict(saved['optimizer']);core.restore_rng(saved['rng']);cursor=copy.deepcopy(saved['partial_ppo'])
        expected.append({'index':index,'commit_id':commit['framework_v2']['commit_id'],'reserve':reserve.estimate(0,0,False)})
    final=cpu({'model':net.state_dict(),'optimizer':opt.state_dict(),'RNG':core.rng_state(),'cursor':cursor})
    torch.save(final,case/'final.pt');backend.close();del net,opt;torch.cuda.empty_cache()
    cold_reports=[]
    for point in (-2,-1):
        guard();command=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'--variant',args.variant,'--arm',args.arm,'--case',str(case),'--point',str(point)]
        child=subprocess.run(command,capture_output=True,text=True,timeout=min(90,max(1,TICKET['deadline_unix']-time.time()-10)),check=False)
        (case/f'cold-{point}.stdout').write_text(child.stdout);(case/f'cold-{point}.stderr').write_text(child.stderr)
        if child.returncode:raise RuntimeError('Fresh cold subprocess failed: '+child.stderr[-1600:])
        cold_reports.append(json.loads((case/f'cold-{point}.json').read_text()))
    result={'variant':args.variant,'arm':args.arm,'parity_max':parity,'complete_game_decisions':len(ds),'overflow_raw_candidates':70,
        'positive_steps':cursor['positive_optimizer_steps'],'whole_BPTT':args.arm=='B','two_native_recovery_points':expected,'full_hash_ACKs':len(acks),
        'fresh_process_cold':cold_reports,'live':live(),'GPU_allocated_peak':torch.cuda.max_memory_allocated(),'science_credit':0,
        'fixture_scope':'Original inherited Transformer code with d16/one block; synthetic rows/static tables; no original scientific checkpoint or native sampling.'}
    (case/'summary.json').write_text(json.dumps(result,indent=2))

def main():
    p=argparse.ArgumentParser();p.add_argument('--variant',choices=['baseline','candidate'],required=True);p.add_argument('--arm',choices=['A','B'],required=True)
    p.add_argument('--case');p.add_argument('--point',type=int);args=p.parse_args();guard();live()
    core,tx,framework=bind(args.variant)
    if args.case:cold(args,core,tx,framework.NativeCheckpoints)
    else:main_case(args,core,tx,framework.NativeCheckpoints)
if __name__=='__main__':main()
