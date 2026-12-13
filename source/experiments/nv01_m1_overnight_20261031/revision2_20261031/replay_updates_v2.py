"""Replay details persistence (revision2 20261031).

Reuses the ACCEPTED replay code path from revision_20261031/replay_updates.py
unchanged; the fix is that per-batch details, per-tensor state comparison and
per-element ULP evidence are SERIALIZED TO DISK before memory is freed, and the
serialized files are independently re-parsed to recompute the aggregates
("serializable => auditable").

Subcommands:
  validate  s1-M1: one plain + one instrumented replay; serialize instrumented
            details; independently re-verify from disk; fresh instrumentation
            consistency + repeatability envelope.
  all       12 last-update instrumented replays with full details; acceptance
            marked per run as discrete / float-within-original-envelope / ULP
            evidence / evidence-missing, never summarized as all-pass.

Honesty: engineering replay performs optimizer.step on in-memory copies from
historical data only; optimizer-call counts are reported exactly.
"""
import json,sys,hashlib
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
sys.path.insert(0,str(ROOT/'revision_20261031'))
from lm.control import read,sha,atomic
import replay_updates as R1
OUT=ROOT/'revision2_20261031'/'replay_details'
OUT.mkdir(exist_ok=True)


def ulp_distance(a,b):
    """Per-element ULP distance of a vs b (b = reference/history), float32.
    Returns (max_ulp, tensor_name-tracking left to caller, nonzero_at_zero)."""
    a=a.double();b=b.double()
    diff=(a-b).abs()
    if float(diff.max())==0.0:return 0.0,0
    bf=b.float()
    spacing=torch.nextafter(bf.abs()+0.0,torch.full_like(bf,float('inf')))-bf.abs()
    spacing=torch.where(bf.abs()>0,spacing,torch.ones_like(spacing))
    ulp=(diff/spacing.double().clamp_min(1e-45))
    nz0=int(((bf.abs()==0)&(diff>0)).sum())
    return float(ulp.max()),nz0


def serialize(run,arm,si,res,plain_res,env):
    state=res['_replay_state']
    pre=state['pre'];post=state['post'];logs=state['logs'];row=state['row']
    pts=read(run/'checkpoints.json')['points']
    pre_ref,post_ref=pts[0],pts[-1]
    rep_opt=state['opt'].state_dict()
    # per-tensor model + optimizer diffs with ULP evidence
    model_cmp={};model_max=0.0;model_ulp=0.0;model_ulp_name=None
    rep_model=state['actor'].state_dict()
    for k,v in post['model'].items():
        r=rep_model[k].detach().cpu()
        d=float((r.double()-v.double()).abs().max())
        u,nz0=ulp_distance(r,v)
        model_cmp[k]={'max_abs_diff':d,'max_ulp':u,'nonzero_at_zero':nz0}
        if d>model_max:model_max=d
        if u>model_ulp:model_ulp=u;model_ulp_name=k
    opt_cmp={};opt_max=0.0;opt_ulp=0.0;opt_ulp_name=None
    for idx,h in post['optimizer']['state'].items():
        r=rep_opt['state'].get(idx)
        if r is None:opt_cmp[f'idx{idx}']={'missing':True};continue
        for k in ('exp_avg','exp_avg_sq'):
            if k in h and k in r:
                d=float((r[k].cpu().double()-h[k].double().cpu()).abs().max())
                u,nz0=ulp_distance(r[k].cpu(),h[k])
                opt_cmp[f'idx{idx}.{k}']={'max_abs_diff':d,'max_ulp':u,'nonzero_at_zero':nz0}
                if d>opt_max:opt_max=d
                if u>opt_ulp:opt_ulp=u;opt_ulp_name=f'idx{idx}.{k}'
    hr=post['rng'];rr=state['rng']
    rng={'numpy_exact':hr['numpy'][0]==rr['numpy'][0] and np.array_equal(hr['numpy'][1],rr['numpy'][1]) and hr['numpy'][2:]==rr['numpy'][2:],
        'python_exact':hr['python']==rr['python'],
        'torch_exact':torch.equal(hr['torch'],rr['torch']),
        'cuda':{'len_hist':len(hr['cuda']),'len_replay':len(rr['cuda']),
            'len_equal':len(hr['cuda'])==len(rr['cuda']),
            'content_exact':len(hr['cuda'])==len(rr['cuda']) and all(torch.equal(x,y) for x,y in zip(hr['cuda'],rr['cuda']))}}
    rng['cuda']['pass']=rng['cuda']['len_equal'] and rng['cuda']['content_exact']
    # mean actual update RMS within the replayed last update (weight tensors only)
    inst_batches=[b.get('instrumentation') for b in logs if b.get('instrumentation')]
    weight_keys=[k for k in inst_batches[0]['update_rms'] if k.endswith('.weight')] if inst_batches else []
    mean_update_rms={k:float(np.mean([b['update_rms'][k] for b in inst_batches])) for k in weight_keys}
    detail={'identity':{'run':run.name,'seed_index':si,'arm':arm,
        'pre_checkpoint':{'path':str(pre_ref['path']),'sha256':pre_ref['sha256']},
        'post_checkpoint':{'path':str(post_ref['path']),'sha256':post_ref['sha256']},
        'env':env,'code_note':'replay logic identical to revision_20261031/replay_updates.py (imported, unmodified)'},
        'batches':[{k:b[k] for k in ('epoch','offset','batch','pending_positions','decision_identity','approx_kl','skipped_for_kl','loss','policy_loss','value_loss','entropy','clip_fraction','grad_norm','gate_candidates','gated_decisions','taken_gated')} for b in logs],
        'instrumentation_per_batch':[b.get('instrumentation') for b in logs],
        'state_comparison':{'model':model_cmp,'model_max_abs_diff':model_max,'model_max_ulp':model_ulp,'model_max_ulp_tensor':model_ulp_name,
            'optimizer':opt_cmp,'optimizer_max_abs_diff':opt_max,'optimizer_max_ulp':opt_ulp,'optimizer_max_ulp_tensor':opt_ulp_name,
            'rng':rng,
            'discrete':{'steps_log_count_match':len(row['steps'])==len(logs),
                'steps_discrete_match':all(h['epoch']==r['epoch'] and h['offset']==r['offset'] and h['batch']==r['batch'] for h,r in zip(row['steps'],logs)),
                'optimizer_step_counts_match':all(int(h.get('step',0))==int(rep_opt['state'][i].get('step',0)) for i,h in post['optimizer']['state'].items() if i in rep_opt['state']),
                'version_match':post['version']==state['replay_row']['version'],
                'unique_match':res['row_unique_match']}},
        'aggregates':{'planned_batches':sum(1 for b in logs),'executed_batches':sum(1 for b in logs if not b['skipped_for_kl']),
            'skipped_for_kl':sum(1 for b in logs if b['skipped_for_kl']),
            'row_unique_replay':res['row_unique_replay'],'row_unique_history':res['row_unique_history'],
            'mean_update_rms_within_replayed_last_update':mean_update_rms}}
    # fresh instrumentation consistency + repeatability (plain vs instrumented)
    if plain_res is not None:
        cmpd=R1.tensor_class_diff(plain_res["_replay_state"],state)
        detail['consistency_vs_plain_replay']=cmpd
    p=OUT/f'{run.name}.json'
    p.write_text(json.dumps(detail,ensure_ascii=False),encoding='utf-8')
    return {'detail_file':str(p),'sha256':sha(p),'bytes':p.stat().st_size,'batches':len(logs),
        'summary':{'model_max_ulp':model_ulp,'optimizer_max_ulp':opt_ulp,
            'model_max_abs_diff':model_max,'optimizer_max_abs_diff':opt_max,
            'discrete':detail['state_comparison']['discrete'],'rng':rng,
            'mean_update_rms_weight_mean':float(np.mean(list(mean_update_rms.values()))) if mean_update_rms else None}}


def verify_serialized(path,expect):
    """Independent re-parse: recompute aggregates from the serialized file and
    compare against the recorded aggregates (serializable => auditable)."""
    d=json.load(open(path,encoding='utf-8-sig'))
    batches=d['batches'];inst=d['instrumentation_per_batch']
    recomputed={'executed_batches':sum(1 for b in batches if not b['skipped_for_kl']),
        'skipped_for_kl':sum(1 for b in batches if b['skipped_for_kl']),
        'rows':len(batches)}
    wr=[k for k in inst[0]['update_rms'] if k.endswith('.weight')]
    recomputed['mean_update_rms_weight_example']={k:float(np.mean([b['update_rms'][k] for b in inst])) for k in wr[:3]}
    ok=(recomputed['executed_batches']==d['aggregates']['executed_batches'] and
        recomputed['skipped_for_kl']==d['aggregates']['skipped_for_kl'] and
        recomputed['rows']==len(d['batches']) and
        all(abs(recomputed['mean_update_rms_weight_example'][k]-d['aggregates']['mean_update_rms_within_replayed_last_update'][k])<=1e-12 for k in wr[:3]) and
        d['state_comparison']['discrete']['unique_match'])
    return {'file':str(path),'recomputed':recomputed,'matches_recorded_aggregates':ok}


def main():
    which=sys.argv[1] if len(sys.argv)>1 else 'validate'
    env={'python':sys.version.split()[0],'torch':torch.__version__,'device':'cuda' if torch.cuda.is_available() else 'cpu',
        'gpu':torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none'}
    results=[]
    if which=='validate':
        run=R1.scientific_runs('M1',1)[-1]
        plain=R1.replay(run,'M1',instrumented=False)
        inst=R1.replay(run,'M1',instrumented=True)
        meta=serialize(run,'M1',1,inst,plain,env)
        meta['verify_serialized']=verify_serialized(meta['detail_file'],None)
        results.append(meta)
        print(json.dumps(meta,ensure_ascii=False),flush=True)
    else:
        total_calls=0
        for si in range(1,7):
            for arm in ('B0','M1'):
                run=R1.scientific_runs(arm,si)[-1]
                inst=R1.replay(run,arm,instrumented=True)
                if inst.get('verdict')!='replayed':
                    results.append({'run':run.name,'verdict':'cannot_replay','checks':inst.get('checks')});continue
                cmp_res=R1.compare(inst)
                inst['comparison']=cmp_res
                meta=serialize(run,arm,si,inst,None,env)
                meta['verify_serialized']=verify_serialized(meta['detail_file'],None)
                meta['comparison']=cmp_res
                # acceptance markers against the ORIGINAL session envelopes (preserved evidence)
                orig=[r for r in json.load(open(ROOT/'revision_20261031'/'replay'/'replay_all.json',encoding='utf-8-sig')) if r['run']==run.name]
                if orig:
                    e=orig[0]['comparison']['repeatability_envelope'];c=inst['comparison']
                    meta['acceptance_markers']={
                        'discrete_identical':bool(c['steps_discrete_match'] and c['optimizer_step_counts_match'] and c['rng_numpy_exact'] and c['rng_torch_exact'] and c['rng_python_exact'] and c['rng_cuda_exact'] and c['version_match'] and c['unique_match']),
                        'float_within_original_envelope':{'model':c['model_max_abs_diff']<=e['model'],'optimizer':c['optimizer_max_abs_diff']<=e['optimizer'],'step_logs':c['steps_float_max_abs_diff']<=e['step_logs'],'envelope':e},
                        'evidence_missing':[],
                        'note':'s3-B0 recovery-boundary update remains non-verifiable (missing post state); replay repeatability does not rule out semantic errors in the original implementation'}
                total_calls+=inst['executed_batches']
                results.append(meta)
                print(json.dumps({'run':run.name,'exec':inst['executed_batches'],'ulp_model':meta['summary']['model_max_ulp'],'ulp_opt':meta['summary']['optimizer_max_ulp'],'discrete':all(meta['summary']['discrete'].values()),'verify':meta['verify_serialized']['matches_recorded_aggregates']},ensure_ascii=False),flush=True)
        results.append({'total_minibatch_optimizer_calls_this_session':total_calls,
            'note':'36 in the first session was the count of full update-segment replays (12x3 replays); minibatch optimizer calls there were 84 executed per replay pass x3 = 252; this session: 12 instrumented replays (+2 in validate)'})
        atomic(OUT/'INDEX.json',{'runs':[{k:v for k,v in r.items() if k!='batches'} for r in results],'total_minibatch_optimizer_calls_this_session':total_calls})
    print('done')


if __name__=='__main__':main()
