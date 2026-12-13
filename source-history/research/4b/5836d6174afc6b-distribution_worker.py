"""Read-only CPU/CUDA full-distribution audit of the sealed engineering points."""
import argparse,copy,json,types,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gpu_worker as g
torch=g.torch

def distributions(core,net,decisions,stop):
    memory=None;all_probs=[];logps=[];values=[];supports=[]
    recurrent=bool(getattr(net,'recurrent',False))
    cache=getattr(net,'_tr17_action_plan_cache',None)
    if cache is not None:cache.check_model(net)
    with torch.no_grad():
        for d in decisions:
            if recurrent and d['sequence_start']:memory=None
            selected=0.
            for j,s in enumerate(d['steps']):
                rows=torch.from_numpy(s['rows']).to(next(net.parameters()).device)
                if recurrent:scores,value,memory=net.forward_step(rows,memory,advance=j==0)
                else:scores,value=net.forward_eval(rows)
                logits=core.merged_scores(scores,s['mapping'],s['n'],stop,cache) if cache is not None else core.merged_scores(scores,s['mapping'],s['n'],stop)
                dist=torch.distributions.Categorical(logits=logits.double())
                all_probs.append(g.cpu(dist.probs));supports.append(g.cpu(dist.logits<-1e8))
                selected+=float(dist.logits[s['target']])
                if j==0:values.append(float(value[0,0]))
            logps.append(selected)
            if recurrent and d['terminal']:memory=None
    return {'probabilities':all_probs,'selected_joint_logp':logps,'values':values,'legal_support':supports}

def main():
    p=argparse.ArgumentParser();p.add_argument('--variant',choices=['baseline','candidate'],required=True);p.add_argument('--arm',choices=['A','B'],required=True);args=p.parse_args()
    g.guard();g.live();core,tx,_=g.bind(args.variant)
    from ptcg_lab.fo_v2.checkpoint import Checkpoints
    from ptcg_lab.fo_v2.durable import HashEvidence,read,safe
    from ptcg_lab.fo_v2.io_budget import ReadEnvelope
    from ptcg_lab.framework_v2_training import semantic_digest
    source=g.ROOT.parents[1]/g.TICKET['source_case']/'packet/gpu-results'/(args.variant+'-'+args.arm)
    if source.is_symlink() or not source.is_dir():raise ValueError('Bound source engineering point absent')
    reader=ReadEnvelope(4*2**20);checker=object.__new__(Checkpoints)
    checker.root=source;checker.run_id=source.name;checker.epoch=1;checker.path=source/'recovery-v2.json'
    checker.objects=types.SimpleNamespace(evidence=HashEvidence(source,reader),reader=reader)
    index=read(checker.path);checker._validate_index(index,fresh=True);results=[]
    for point_index in (-2,-1):
        g.guard();saved,point=checker.restore(point_index);saved.pop('v2_reference_map')
        digest=saved.pop('state_semantic_sha256')
        if semantic_digest(saved)!=digest:raise RuntimeError('Read-only full checkpoint semantic digest differs')
        model,b=g.model(core,args.arm,False);model.load_state_dict(saved['model']);ds=saved['fixture_decisions']
        before=distributions(core,model,ds,b.STOP);model.to('cuda')
        if args.variant=='candidate':
            from ptcg_lab.tr17_candidate_switches import install_model,NAMES
            install_model(model,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
        after=distributions(core,model,ds,b.STOP)
        if g.error(before['legal_support'],after['legal_support'])!=0:raise RuntimeError('Legal support changed')
        errors={k:g.error(before[k],after[k]) for k in ('probabilities','selected_joint_logp','values')}
        if any(v>1e-4 for v in errors.values()):raise RuntimeError('Frozen1e-4 distribution gate failed: '+str(errors))
        results.append({'point':point_index,'source_commit_id':point['commit_id'],'errors':errors,'decisions':len(ds),'positive_steps_executed':0})
        del model;torch.cuda.empty_cache()
    output=g.ROOT/'distribution-results';output.mkdir(exist_ok=True)
    summary={'variant':args.variant,'arm':args.arm,'points':results,'status':'PASS','scope':'Actual CUDA, archived synthetic engineering inputs; original scientific checkpoint/native inputs not loaded.','live':g.live(),'science_credit':0}
    (output/(args.variant+'-'+args.arm+'.json')).write_text(json.dumps(summary,indent=2))
if __name__=='__main__':main()
