"""Diagnostic residual-head probe on public observations. Not win-rate evidence."""
import gzip,json,sys,collections
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,inside,atomic
from lm.model import build
from lm.features import DIM


PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'
DECK=list(map(int,(BUNDLE/'deck.csv').read_text(encoding='utf-8-sig').split()))
LM02=ROOT.parent/'local_modeling_20261029'/'LM02_fieldwise'


def load_actor(checkpoint_ref):
    path=Path(checkpoint_ref['path'])
    if not path.is_absolute():
        candidate=ROOT/path
        if not candidate.exists():candidate=LM02/path  # LM02 endpoint refs are relative to LM02
        path=candidate
    if sha(path)!=checkpoint_ref['sha256']:raise ValueError('Checkpoint bytes changed: '+str(path))
    saved=torch.load(path,map_location='cpu',weights_only=False)
    arm=saved.get('arm')
    if arm is None:
        # Parent TR11 state: base weights are loaded by build(); the residual
        # head is zero-initialized, so the initial policy is exactly B0.
        actor,features,optimizer=build(PARENT,BUNDLE,'M1','cpu')
        return actor,features,'M1-parent',saved.get('version'),saved.get('unique_PPO_trained_decisions')
    actor,features,optimizer=build(PARENT,BUNDLE,arm,'cpu')
    actor.load_state_dict(saved['model'])
    return actor,features,arm,saved.get('version'),saved.get('new_unique')


def observations_from_lm02(max_traces_per_stratum=20,max_entries_per_trace=60):
    rows=[]
    for run in sorted((LM02/'runs').iterdir()):
        cfgp=run/'config.json'
        if not cfgp.exists():continue
        try:cfg=read(cfgp)
        except Exception:continue
        if cfg.get('mode')!='evaluate' or cfg.get('replicate')!=2 or cfg.get('arm')!='M1':continue
        outp=run/'outcomes.json'
        if not outp.exists():continue
        for row in read(outp):
            rows.append((Path(row['public_trace_path']),row['assignment']['opponent'],row['assignment']['seat']))
    picked=collections.defaultdict(list)
    for path,opponent,seat in rows:
        if len(picked[(opponent,seat)])<max_traces_per_stratum:picked[(opponent,seat)].append(LM02/path)
    out=[]
    loaded=[]
    for key in sorted(picked):
        for path in picked[key]:
            with gzip.open(path,'rt',encoding='utf-8') as stream:trace=json.load(stream)
            loaded.append((key,trace[:max_entries_per_trace]))
    # Round-robin across opponent/seat strata so a finite decision budget
    # covers all six strata instead of exhausting the first one.
    queues={key:list(traces) for key,traces in ((k,[]) for k in picked)}
    index=0
    while any(loaded):
        key,trace=loaded[index%len(loaded)] if loaded else (None,None)
        if trace:
            queues[key].append((key,trace));loaded.remove((key,trace))
        index+=1
        if index>20000:break
    for key in sorted(queues):out.extend(queues[key])
    return out


def softmax(x):
    e=np.exp(x-x.max());return e/e.sum()


@torch.no_grad()
def probe_checkpoint(checkpoint_ref,observation_sets,max_entries=6000):
    actor,features,arm,version,unique=load_actor(checkpoint_ref)
    stats=collections.Counter();per=collections.defaultdict(collections.Counter)
    prob_deltas=[];attach_residuals=[]
    budget=max_entries
    for (opponent,seat),trace in observation_sets:
        if budget<=0:break
        for entry in trace:
            if budget<=0:break
            ob=entry['observation'];sel=ob.get('select') or {}
            options=sel.get('option') or []
            if sel.get('maxCount',0)==0 or sel.get('minCount',0)!=sel.get('maxCount',0) or len(options)<2:continue
            tracker=features.Tracker(DECK);tracker.update(ob)
            rows,mapping=features.make(ob,tracker,0,[])
            with torch.no_grad():
                on_scores,_=actor.forward_eval(torch.from_numpy(rows))
                actor.arm='B0'
                off_scores,_=actor.forward_eval(torch.from_numpy(rows))
                actor.arm=arm
            on=on_scores[0].numpy();off=off_scores[0].numpy()
            mask=features.field(rows[0,:features.b.OBS_SIZE],'opt_mask')
            legal=mask!=0
            if int(legal.sum())<2:continue
            p_on=softmax(np.where(legal,on,-1e9));p_off=softmax(np.where(legal,off,-1e9))
            prob_deltas.append(float(np.abs(p_on-p_off).max()))
            k=per[(opponent,seat)];stats['decisions']+=1;k['decisions']+=1
            if int(np.argmax(p_on))!=int(np.argmax(p_off)):stats['first_action_changes']+=1;k['first_action_changes']+=1
            extra=rows[:,features.b.OBS_SIZE:].reshape(len(rows),-1,2*DIM)
            cands=[]
            for j in range(min(len(options),legal.shape[0])):
                if not legal[j]:continue
                mi=mapping[0][j] if j<len(mapping[0]) else -1
                if 0<=mi<extra.shape[1] and float(extra[0,mi,0])>0:cands.append(j)
            if cands:
                stats['attach_decisions']+=1;k['attach_decisions']+=1
                for j in cands:
                    r=abs(float(on[j]-off[j]));attach_residuals.append(float(on[j]-off[j]))
                    k['attach_residual_sum']+=r;k['attach_residual_n']+=1
            budget-=1
    q=lambda arr,p: (float(np.quantile(arr,p)) if len(arr) else None)
    return {'checkpoint':{'path':checkpoint_ref.get('path'),'sha256':checkpoint_ref.get('sha256'),'label':checkpoint_ref.get('label')},
        'observed_decisions':stats['decisions'],
        'first_action_change_rate':stats['first_action_changes']/max(1,stats['decisions']),
        'max_prob_delta_mean':float(np.mean(prob_deltas)) if prob_deltas else 0.,
        'max_prob_delta_p95':q(prob_deltas,.95),'max_prob_delta_max':q(prob_deltas,1.0),
        'attach_candidate_decisions':stats['attach_decisions'],
        'attach_candidate_share':stats['attach_decisions']/max(1,stats['decisions']),
        'attach_residual_abs_mean':float(np.mean(np.abs(attach_residuals))) if attach_residuals else 0.,
        'attach_residual_abs_max':q(attach_residuals,1.0) if attach_residuals else 0.,
        'per_opponent_seat':{f'{o}/seat{s}':{**v,'first_action_change_rate':v['first_action_changes']/max(1,v['decisions']),
            'attach_residual_abs_mean':v['attach_residual_sum']/max(1,v['attach_residual_n'])} for (o,s),v in sorted(per.items())},
        'model_arm':arm,'model_version':version,'model_unique':unique,
        'claim':'diagnostic_of_feature_use_only_not_win_rate_evidence'}


def main():
    which=sys.argv[1] if len(sys.argv)>1 else 'old'
    obs=observations_from_lm02()
    if which=='old':
        targets=[]
        for name in ('control/r2-M1-endpoint.json','control/r1-M1-endpoint.json'):
            p=LM02/name
            if p.exists():
                ref=dict(read(p));ref['label']='LM02_'+name.split('/')[-1].replace('-endpoint.json','')
                targets.append(ref)
        targets.append({'path':str(ROOT/'checkpoints/TR11_parent.pt'),'sha256':sha(ROOT/'checkpoints/TR11_parent.pt'),'label':'parent_initial_zero_residual'})
    else:
        targets=[dict(read(ROOT/'control'/f'{name}-endpoint.json'),label=name) for name in sys.argv[2:]]
    results=[]
    for ref in targets:
        results.append(probe_checkpoint(ref,obs))
        r=results[-1]
        print(json.dumps({'probed':ref.get('label'),'arm':r['model_arm'],'decisions':r['observed_decisions'],
            'first_action_change_rate':round(r['first_action_change_rate'],5),
            'max_prob_delta_mean':round(r['max_prob_delta_mean'],6),
            'attach_share':round(r['attach_candidate_share'],4),
            'attach_residual_abs_mean':round(r['attach_residual_abs_mean'],5)},ensure_ascii=False),flush=True)
    atomic(ROOT/'reports'/('RESIDUAL_DIAGNOSTIC_old.json' if which=='old' else 'RESIDUAL_DIAGNOSTIC_endpoints.json'),results)


if __name__=='__main__':main()
