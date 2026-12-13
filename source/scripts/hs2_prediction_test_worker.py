"""One frozen800-source blind test after BOTH validation selections."""
from pathlib import Path
import gzip,hashlib,json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.learned_hand import load_hand_model
from ptcg_lab.hs2_predictor import load
from ptcg_lab.hs2_features import PublicEncoder
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs2_supervision import packed_examples,evaluate_bo3
from ptcg_lab.hs2_examples import read_bo3
from ptcg_lab.hs2_test_metrics import calibration,summarize
from hs2_prepare_worker import write_gzip


def public_deck_hashes(row,root):
    """Recover reporting strata from each seat's already retained own deck."""
    if row.get('deck_hashes') is not None:return row['deck_hashes']
    decks={}
    with gzip.open(root/row['aligned_source']['public']['path'],'rt',encoding='utf-8') as stream:
        for line in stream:
            actor=json.loads(line);seat=str(actor['seat']);deck=sorted(actor['own_deck'])
            assert len(deck)==60
            if seat in decks:assert decks[seat]==deck
            decks[seat]=deck
            if set(decks)=={'0','1'}:break
    assert set(decks)=={'0','1'}
    return {k:hashlib.sha256(json.dumps(v).encode()).hexdigest() for k,v in decks.items()}


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);folder=ROOT/p['output_folder'];folder.mkdir(parents=True,exist_ok=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    for key in ('selection','test_protocol','data_index','roster','training_deck_prior','model_protocol'):
        assert sha256(ROOT/p[key]['path'])==p[key]['sha256']
    selection=read_json(ROOT/p['selection']['path']);assert selection['models']==p['models']
    protocol=read_json(ROOT/p['test_protocol']['path']);roster=read_json(ROOT/p['roster']['path']);index=read_json(ROOT/p['data_index']['path'])
    reserved={v['episode_id'] for v in index['sources'] if v['status']=='reserved_test_public_hash_only'}
    sources=[v for v in roster['sources'] if v['episode_id'] in reserved];assert len(sources)==protocol['reserved_test_BO3']==800
    assert all(v['partition']=='test' for v in sources)
    encoder=PublicEncoder(read_json(ROOT/p['model_protocol']['path'])['card_ids'])
    model_refs={**p['models'],'historical':selection['historical_model']};models={}
    for kind,binding in model_refs.items():
        assert sha256(ROOT/binding['path'])==binding['sha256']
        models[kind]=load(ROOT/binding['path']).model if kind=='large' else load_hand_model(ROOT/binding['path'])
    selected=selection['selected_variant'];assert selected in ('small','large');prior=np.asarray(selection['training_class_prior'],dtype=np.float64)
    assert len(prior)==3 and np.all(prior>0) and abs(prior.sum()-1)<1e-12
    decks=[v['cards'] for v in read_json(ROOT/p['training_deck_prior']['path'])['decks']]
    rows=[];rejected=[];archives={};journal=folder/'test-results.jsonl'
    if journal.exists():
        content=journal.read_bytes();assert not content or content.endswith(b'\n')
        for line in content.splitlines():
            value=json.loads(line);(rejected if value.get('rejected') else rows).append(value)
    done={v['episode_id'] for v in rows+rejected};assert len(done)==len(rows)+len(rejected)
    assert done<=reserved
    first=folder/'FIRST_HELDOUT_TARGET_OPENED.json'
    if not first.exists():atomic_json(first,{'at':utcnow(),'selection':p['selection'],'test_protocol':p['test_protocol'],
        'models':model_refs,'selected_variant':selected,'choice_fixed_before_any_new_test_target_decode':True})
    def report():
        result={'at':utcnow(),'case':'HS2_test','complete':len(done)==800,'processed_BO3':len(done),'test_requested_BO3':800,
            'test_aligned_BO3':len(rows),'test_rejected_BO3':len(rejected),'selected_variant':selected,'new_optimizer_steps':0,
            'test_models_not_selected_or_changed_by_test':True}
        atomic_json(job/'progress.json',result);return result
    report()
    for source in sources:
        eid=source['episode_id']
        if eid in done:continue
        if time.time()>p['work_deadline_unix']-180:break
        try:
            day=source['date']
            if day not in archives:
                path=Path(p['project_root'])/'datasets/HS2-scale-20261116/official-originals'/(day+'.zip')
                # SHA was independently verified at acquisition; bind retained
                # original again before the first test member from this ZIP.
                package=next(v for v in read_json(ROOT/p['packages']['path'])['packages'] if v['date']==day)
                assert sha256(path)==package['sha256'];archives[day]=zipfile.ZipFile(path)
            raw=archives[day].read(source['archive_member']);assert hashlib.sha256(raw).hexdigest()==source['raw_sha256']
            examples,summary=extract_aligned(json.loads(raw),eid);del raw
            public=write_gzip(folder/'aligned/public'/(eid+'.jsonl.gz'),(a for a,t in examples),ROOT)
            targets=write_gzip(folder/'aligned/targets'/(eid+'.jsonl.gz'),(t for a,t in examples),ROOT)
            aligned={'episode_id':eid,'partition':'test','status':'aligned','summary':summary,'public':public,'targets':targets}
            data=packed_examples(read_bo3(ROOT,aligned,decks,encoder));scores={}
            for variant,model in models.items():
                kind='large' if variant=='large' else 'small';score=evaluate_bo3(model,data,kind,encoder,protocol['candidate_seed'])
                score['hand_calibration']=calibration(model,data,kind,encoder,protocol['candidate_seed'],protocol['diagnostics'])
                fractions=np.asarray(score['value_class_fraction']);score['prior_value_nll']=float(-np.dot(fractions,np.log(prior)))
                score['prior_value_brier']=float(1+(prior**2).sum()-2*np.dot(fractions,prior));scores[variant]=score
            value={'episode_id':eid,'deck_hashes':source.get('own_deck_hashes',source.get('deck_hashes')),'scores':scores,'aligned_source':aligned};rows.append(value)
        except (ValueError,AssertionError,KeyError) as exc:
            value={'episode_id':eid,'rejected':True,'reason':type(exc).__name__+': '+str(exc)[:400]};rejected.append(value)
        with journal.open('a',encoding='utf-8') as stream:stream.write(json.dumps(value,separators=(',',':'))+'\n');stream.flush();os.fsync(stream.fileno())
        done.add(eid);report()
    result=report()
    if result['complete']:
        scores,differences=summarize(rows,selected,protocol['minimum_eligible_BO3']);result.update(models=scores,
            capacity_and_historical_differences=differences,prediction_admission_passed=scores[selected]['admission_passed'],
            models_selected_before_test=p['selection'],test_protocol=p['test_protocol'],strength_improvement_claimed=False,
            no_test_driven_epoch_or_model_selection=True,champion_updated=False,new_PPO_decisions=0,
            historical_comparison_not_pure_data_causality=True,large_vs_small_architecture_and_encoding_not_pure_parameter_causality=True)
        strata={}
        recovered={}
        for row in rows:
            hashes=public_deck_hashes(row,ROOT);key='|'.join(str(hashes[str(i)]) for i in (0,1))
            if row.get('deck_hashes') is None:recovered[row['episode_id']]=hashes
            group=strata.setdefault(key,{'BO3':0,'metrics':{k:[] for k in models}});group['BO3']+=1
            for variant in models:group['metrics'][variant].append({k:row['scores'][variant][k] for k in ('hand_nll','value_nll','value_brier')})
        for group in strata.values():
            for variant,values in group['metrics'].items():group['metrics'][variant]={k:float(np.mean([v[k] for v in values if v[k] is not None])) if any(v[k] is not None for v in values) else None for k in ('hand_nll','value_nll','value_brier')}
        atomic_json(folder/'DECK_STRATA.json',strata)
        if recovered:atomic_json(folder/'DECK_HASH_REPORT_RECOVERY.json',{'at':utcnow(),'source':'Retained aligned actor own_deck, same sorted-list SHA convention as validation','episode_deck_hashes':recovered,'original_test_journal_unchanged':True,'new_inference_or_optimizer_steps':0})
    atomic_json(folder/'metrics.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for path in folder.rglob('*'):
            if path.is_file():archive.write(path,path.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
