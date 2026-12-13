"""Historical PPO update replay acceptance (engineering replay in an isolated copy).

Replays the LAST update of each scientific NV01 training run from its preserved
pre-state checkpoint (points[0]) through the ORIGINAL ppo_step in the ORIGINAL
environment (CUDA, TF32 off), with per-epoch re-permutation and real
optimizer.step, then compares the replayed post-state against the preserved
post-state checkpoint (points[-1]).

Honesty note: this engineering replay PERFORMS OPTIMIZER UPDATES on an in-memory
diagnostic copy from historical data only. It collects no new samples, produces
no scientific candidate, and adds no scientific training volume.
"""
import gzip,json,sys,time
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic
from lm.model import build
from lm.recovery import recover_tail
from ptcg_lab.rl_core import gae,ppo_step,rng_state,restore_rng
from ptcg_lab.ppo_accounting import update_decisions

PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'
OUT=ROOT/'revision_20261031'/'replay'
DEVICE='cuda'


def scientific_runs(arm,seed_index):
    out=[]
    for r in sorted((ROOT/'runs').iterdir()):
        cp=r/'config.json'
        if not cp.exists():continue
        c=read(cp)
        if c.get('mode')=='train' and c.get('arm')==arm and c.get('replicate')==seed_index and not c.get('engineering_only'):
            out.append(r)
    return out


def load_pair(run):
    """Return (pre_ref,post_ref,pre,post,checks). Does NOT assume points[0] is the
    target update start; verifies the chain explicitly."""
    points=read(run/'checkpoints.json')['points']
    pre_ref,post_ref=points[0],points[-1]
    pre_path=ROOT/pre_ref['path'];post_path=ROOT/post_ref['path']
    checks={'pre_sha_ok':sha(pre_path)==pre_ref['sha256'],'post_sha_ok':sha(post_path)==post_ref['sha256'],
        'two_points_retained':len(points)==2}
    pre=torch.load(pre_path,map_location='cpu',weights_only=False)
    post=torch.load(post_path,map_location='cpu',weights_only=False)
    row=post['updates'][-1]
    checks.update({
        'pre_version':pre['version'],'post_version':post['version'],
        'chain_version_plus1':pre['version']+1==post['version'],
        'row_version_matches_post':row['version']==post['version'],
        'row_decisions_matches_pending':row['decisions']==len(pre['pending']),
        'unique_chain':post['new_unique']==pre['new_unique']+row['unique_PPO_trained_decisions'],
        'updates_grow_by_one':len(post['updates'])==len(pre['updates'])+1,
        'pre_pending_nonempty':len(pre['pending'])>0,'post_pending_empty':len(post['pending'])==0,
        'updates_versions_contiguous':[u['version'] for u in post['updates']]==list(range(pre['updates'][0]['version'],post['version']+1))})
    checks['chain_ok']=all(v is True for k,v in checks.items() if isinstance(v,bool))
    return pre_ref,post_ref,pre,post,row,checks


def count_gates(batch,base_width):
    cands=0;gated_decisions=0;taken_gated=0
    for d in batch:
        has=False
        for s in d['steps']:
            extra=s['rows'][0][base_width:].reshape(64,64)
            gates=[float(extra[j,0]) for j in range(s['n'])]
            g=sum(1 for x in gates if x>0);cands+=g;has=has or g>0
            if 0<=int(s['target'])<s['n'] and gates[int(s['target'])]>0:taken_gated+=1
        if has:gated_decisions+=1
    return {'gate_candidates':cands,'gated_decisions':gated_decisions,'taken_gated':taken_gated,'batch_decisions':len(batch)}


def replay(run,arm,instrumented=True):
    pre_ref,post_ref,pre,post,row,checks=load_pair(run)
    if not checks['chain_ok']:return {'run':run.name,'verdict':'cannot_replay_chain','checks':checks}
    torch.set_num_threads(12)
    torch.backends.cuda.matmul.allow_tf32=False
    actor,features,opt=build(PARENT,BUNDLE,arm,DEVICE)
    actor.load_state_dict(pre['model'])
    opt.load_state_dict(pre['optimizer'])
    restore_rng(pre['rng'])
    pending=pre['pending'];base_width=actor.base_width
    adv,ret=gae(pending,1.,1.);adv=(adv-adv.mean())/(adv.std()+1e-8)
    capture={};logs=[];planned=executed=skipped=0;early=False
    named=[(n,p) for n,p in actor.named_parameters() if p.requires_grad]
    import torch.nn.utils as U
    orig_clip=U.clip_grad_norm_;orig_step=opt.step
    try:
        if instrumented:
            def clip_wrap(params,max_norm,**kw):
                total=orig_clip(params,max_norm,**kw)
                capture['pre_clip_norm']=float(total)
                capture['clip_coef']=min(1.0,max_norm/float(total)) if float(total)>0 else 1.0
                capture['grad_rms_post_clip']={n:float(p.grad.detach().double().pow(2).mean().sqrt()) for n,p in named if p.grad is not None}
                return total
            U.clip_grad_norm_=clip_wrap
            def step_wrap(*a,**k):
                before={n:p.detach().clone() for n,p in named}
                capture['adam_step_before']={n:(int(opt.state[p]['step']) if p in opt.state else 0) for n,p in named}
                out=orig_step(*a,**k)
                capture['update_rms']={n:float((p.detach()-before[n]).double().pow(2).mean().sqrt()) for n,p in named}
                capture['adam_step_after']={n:(int(opt.state[p]['step']) if p in opt.state else 0) for n,p in named}
                return out
            opt.step=step_wrap
        began=time.monotonic()
        for epoch in range(2):
            indices=np.random.permutation(len(pending))
            offset=0
            while offset<len(indices):
                planned+=1;capture.clear()
                chosen=indices[offset:offset+256]
                batch=[pending[i] for i in chosen]
                gates=count_gates(batch,base_width)
                m=ppo_step(actor,opt,batch,adv[chosen],ret[chosen],actor.stop,
                    clip=.2,entropy_coef=.01,value_coef=.5,max_grad_norm=.5,target_kl=.02,normalize_advantages=False)
                entry={'epoch':epoch,'offset':int(offset),'batch':int(len(chosen)),
                    'pending_positions':[int(i) for i in chosen],
                    'decision_identity':[{'series_id':int(d['series_id']),'learner_seat':int(d['learner_seat']),'round':int(d['round'])} for d in batch],
                    **m,**gates}
                if instrumented:entry['instrumentation']={k:capture.get(k) for k in ('pre_clip_norm','clip_coef','grad_rms_post_clip','update_rms','adam_step_before','adam_step_after')}
                logs.append(entry)
                if m['skipped_for_kl']:skipped+=1;early=True;break
                executed+=1;offset+=len(chosen)
            if early:break
        elapsed=time.monotonic()-began
    finally:
        U.clip_grad_norm_=orig_clip
        opt.step=orig_step
    replay_row={'version':pre['version']+1,'decisions':len(pending),'steps':logs,
        'series_ids':list(dict.fromkeys(d['series_id'] for d in pending))}
    replay_unique=None;row_error=None
    try:replay_unique=update_decisions(replay_row)
    except Exception as exc:row_error=repr(exc)
    replay_rng=rng_state()
    state={'actor':actor,'opt':opt,'rng':replay_rng,'pre':pre,'post':post,'logs':logs,'row':row,'replay_row':replay_row}
    return {'run':run.name,'arm':arm,'verdict':'replayed','checks':checks,
        'planned_batches':planned,'executed_batches':executed,'skipped_for_kl':skipped,
        'batches_not_executed_after_early_stop':0 if not early else max(0,2*((len(pending)+255)//256)-planned),
        'replay_seconds':round(elapsed,1),'instrumented':instrumented,
        'row_unique_replay':replay_unique,'row_unique_history':row['unique_PPO_trained_decisions'],
        'row_unique_match':replay_unique==row['unique_PPO_trained_decisions'],
        'row_error':row_error,'_replay_state':state}
    logs=[];planned=executed=skipped=0;early=False
    began=time.monotonic()
    for epoch in range(2):
        indices=np.random.permutation(len(pending))
        offset=0
        while offset<len(indices):
            planned+=1
            capture.clear()
            chosen=indices[offset:offset+256]
            batch=[pending[i] for i in chosen]
            gates=count_gates(batch,base_width)
            m=ppo_step(actor,opt,batch,adv[chosen],ret[chosen],actor.stop,
                clip=.2,entropy_coef=.01,value_coef=.5,max_grad_norm=.5,target_kl=.02,normalize_advantages=False)
            entry={'epoch':epoch,'offset':int(offset),'batch':int(len(chosen)),
                'pending_positions':[int(i) for i in chosen],
                'decision_identity':[{'series_id':int(d['series_id']),'learner_seat':int(d['learner_seat']),'round':int(d['round'])} for d in batch],
                **m,**gates}
            if instrumented:entry['instrumentation']={k:capture.get(k) for k in ('pre_clip_norm','clip_coef','grad_rms_post_clip','update_rms','adam_step_before','adam_step_after')}
            logs.append(entry)
            if m['skipped_for_kl']:skipped+=1;early=True;break
            executed+=1;offset+=len(chosen)
        if early:break
    elapsed=time.monotonic()-began
    replay_row={'version':pre['version']+1,'decisions':len(pending),'steps':logs,
        'series_ids':list(dict.fromkeys(d['series_id'] for d in pending))}
    try:replay_unique=update_decisions(replay_row)
    except Exception as exc:replay_unique=None;replay_row_error=repr(exc)
    else:replay_row_error=None
    replay_rng=rng_state()
    return {'run':run.name,'arm':arm,'verdict':'replayed','checks':checks,
        'planned_batches':planned,'executed_batches':executed,'skipped_for_kl':skipped,
        'batches_not_executed_after_early_stop':0 if not early else max(0,2*((len(pending)+255)//256)-planned),
        'replay_seconds':round(elapsed,1),'instrumented':instrumented,
        'row_unique_replay':replay_unique,'row_unique_history':row['unique_PPO_trained_decisions'],
        'row_unique_match':replay_unique==row['unique_PPO_trained_decisions'],
        'row_error':replay_row_error,
        '_replay_state':{'actor':actor,'opt':opt,'rng':replay_rng,'pre':pre,'post':post,'logs':logs,'row':row,'replay_row':replay_row}}


def compare(state):
    """Discrete identities exact; floats report actual max abs error."""
    actor=state['_replay_state']['actor'];opt=state['_replay_state']['opt']
    post=state['_replay_state']['post'];logs=state['_replay_state']['logs'];row=state['_replay_state']['row']
    post_rng=state['_replay_state']['post']['rng'];r_rng=state['_replay_state']['rng']
    res={'run':state['run']}
    # per-batch log agreement vs history (floats + discrete)
    hist_steps=row['steps'];max_log_diff=0.0;log_keys_match=True
    if len(hist_steps)!=len(logs):log_keys_match=False
    for h,r in zip(hist_steps,logs):
        for k in ('epoch','offset','batch'):
            if h[k]!=r[k]:log_keys_match=False
        for k in ('loss','policy_loss','value_loss','entropy','approx_kl','grad_norm','clip_fraction'):
            if k in h and k in r:max_log_diff=max(max_log_diff,abs(float(h[k])-float(r[k])))
    res['steps_log_count_match']=len(hist_steps)==len(logs)
    res['steps_discrete_match']=log_keys_match
    res['steps_float_max_abs_diff']=max_log_diff
    # model tensors
    post_model=post['model'];rep_model=actor.state_dict()
    model_diff=0.0;model_exact=True
    for k,v in post_model.items():
        r=rep_model[k].detach().cpu()
        if not torch.equal(r,v):model_exact=False
        model_diff=max(model_diff,float((r.double()-v.double()).abs().max()))
    res['model_bit_exact']=model_exact;res['model_max_abs_diff']=model_diff
    # optimizer state (indices follow the saved mapping; compare aligned tensors)
    rep_opt=opt.state_dict();hist_opt=post['optimizer']
    opt_exact=True;opt_diff=0.0;step_match=True
    for idx,h_state in hist_opt['state'].items():
        r_state=rep_opt['state'].get(idx)
        if r_state is None:opt_exact=False;continue
        if int(h_state.get('step',0))!=int(r_state.get('step',0)):step_match=False
        for k in ('exp_avg','exp_avg_sq'):
            if k in h_state and k in r_state:
                if not torch.equal(r_state[k].cpu(),h_state[k]):opt_exact=False
                opt_diff=max(opt_diff,float((r_state[k].cpu().double()-h_state[k].double()).abs().max()))
    res['optimizer_bit_exact']=opt_exact;res['optimizer_max_abs_diff']=opt_diff
    res['optimizer_step_counts_match']=step_match
    # rng (full state comparison)
    a,b=post_rng['numpy'],r_rng['numpy']
    res['rng_numpy_exact']=(a[0]==b[0] and np.array_equal(a[1],b[1]) and a[2]==b[2] and a[3]==b[3] and a[4]==b[4])
    res['rng_python_exact']=post_rng['python']==r_rng['python']
    res['rng_torch_exact']=torch.equal(post_rng['torch'],r_rng['torch'])
    res['rng_cuda_exact']=all(torch.equal(x,y) for x,y in zip(post_rng['cuda'],r_rng['cuda']))
    # counters
    res['version_match']=post['version']==state['_replay_state']['replay_row']['version']
    res['unique_match']=state['row_unique_match']
    return res


def free_state(state):
    s=state.pop('_replay_state',None)
    if s:
        del s['actor'];del s['opt']
        for k in ('pre','post'):s[k].clear() if hasattr(s[k],'clear') else None


def tensor_class_diff(a_state,b_state):
    model=max(float((a_state['actor'].state_dict()[k].double().cpu()-b_state['actor'].state_dict()[k].double().cpu()).abs().max()) for k in a_state['actor'].state_dict())
    ra=a_state['opt'].state_dict();rb=b_state['opt'].state_dict()
    opt=0.0
    for idx,h in rb['state'].items():
        r=ra['state'].get(idx)
        for k in ('exp_avg','exp_avg_sq'):
            if r is not None and k in h:opt=max(opt,float((r[k].double().cpu()-h[k].double().cpu()).abs().max()))
    logs=0.0
    for h,r in zip(a_state['logs'],b_state['logs']):
        for k in ('loss','policy_loss','value_loss','entropy','approx_kl','grad_norm','clip_fraction'):
            if k in h and k in r:logs=max(logs,abs(float(h[k])-float(r[k])))
    return {'model':model,'optimizer':opt,'step_logs':logs}


def main():
    which=sys.argv[1] if len(sys.argv)>1 else 's1M1'
    jobs=[]
    if which=='s1M1':jobs=[('M1',1)]
    elif which=='all':jobs=[(a,s) for s in range(1,7) for a in ('B0','M1')]
    results=[]
    for arm,si in jobs:
        run=scientific_runs(arm,si)[-1]
        # Three same-environment replays: one plain (instrumentation consistency
        # reference) and two instrumented (independent pair -> repeatability envelope).
        plain=replay(run,arm,instrumented=False)
        instA=replay(run,arm,instrumented=True)
        instB=replay(run,arm,instrumented=True)
        if any(r.get('verdict')!='replayed' for r in (plain,instA,instB)):
            results.append({'run':run.name,'verdict':'cannot_replay','details':{k:{kk:v for kk,v in r.items() if kk!='_replay_state'} for k,r in (('plain',plain),('instA',instA),('instB',instB))}})
            continue
        envelope=tensor_class_diff(instA['_replay_state'],instB['_replay_state'])
        inst_consistency=tensor_class_diff(plain['_replay_state'],instA['_replay_state'])
        cmp_res=compare(instA)
        cmp_res['repeatability_envelope']=envelope
        cmp_res['instrumentation_consistency']=inst_consistency
        # Fixed a-priori factor (declared before the full acceptance run): the
        # plain-vs-instrumented spread may exceed a single instrumented pair by
        # ULP-level jitter; neutrality fails only on gross perturbation.
        cmp_res['instrumentation_neutral']=all(inst_consistency[k]<=4*max(envelope[k],1e-12) for k in ('model','optimizer','step_logs'))
        cmp_res['acceptance']=(cmp_res['instrumentation_neutral']
            and cmp_res['model_max_abs_diff']<=envelope['model']
            and cmp_res['optimizer_max_abs_diff']<=envelope['optimizer']
            and cmp_res['steps_float_max_abs_diff']<=envelope['step_logs']
            and cmp_res['steps_discrete_match'] and cmp_res['optimizer_step_counts_match']
            and cmp_res['rng_numpy_exact'] and cmp_res['rng_torch_exact'] and cmp_res['rng_cuda_exact'] and cmp_res['rng_python_exact']
            and cmp_res['unique_match'] and cmp_res['version_match'])
        entry={k:v for k,v in instA.items() if k!='_replay_state'}
        entry['comparison']=cmp_res
        results.append(entry)
        print(json.dumps({k:entry[k] for k in ('run','arm','planned_batches','executed_batches','skipped_for_kl','row_unique_match','replay_seconds')},ensure_ascii=False),flush=True)
        print(json.dumps({k:cmp_res[k] for k in ('model_max_abs_diff','optimizer_max_abs_diff','steps_float_max_abs_diff','repeatability_envelope','instrumentation_neutral','acceptance')},ensure_ascii=False),flush=True)
        free_state(instA);free_state(instB);free_state(plain)
        torch.cuda.empty_cache()
    atomic(OUT/f'replay_{which}.json',results)


if __name__=='__main__':main()
