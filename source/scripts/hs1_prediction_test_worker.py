"""One sealed72-source predictor test, opened after validation model selection."""
from pathlib import Path
import gzip,hashlib,json,math,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.learned_hand import load_hand_model
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_prediction import (read_bo3,evaluate_bo3,hand_calibration_bo3,paired_bo3_interval)
from hs1_label_audit_worker import write_gzip


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    for ref in [p['selection'],p['test_manifest'],p['protocol'],p['training_deck_prior'],*p['models'].values()]:
        assert sha256(ROOT/ref['path'])==ref['sha256']
    selection=read_json(ROOT/p['selection']['path']);assert selection['models']==p['models']
    selected=selection['selected_variant'];assert selected in ('state','history')
    prior=np.array(selection['training_class_prior'],dtype=np.float64)
    assert len(prior)==3 and np.all(prior>0) and abs(prior.sum()-1)<1e-12
    manifest=read_json(ROOT/p['test_manifest']['path']);assert len(manifest['episodes'])==72
    assert {r['partition'] for r in manifest['episodes']}=={'test'}
    decks=[row['cards'] for row in read_json(ROOT/p['training_deck_prior']['path'])['decks']]
    models={variant:load_hand_model(ROOT/ref['path']) for variant,ref in p['models'].items()}
    rows=[];rejected=[]
    atomic_json(output/'FIRST_HELDOUT_TARGET_OPENED.json',{'at':utcnow(),'selection':p['selection'],'models':p['models'],
        'selected_variant':selected,'test_manifest':p['test_manifest'],'model_choice_fixed_before_any_new_test_target_decode':True})
    for source in manifest['episodes']:
        if time.time()>p['work_deadline_unix']-90:break
        try:
            path=ROOT/source['path'];assert sha256(path)==source['compressed_sha256']
            with gzip.open(path,'rb') as stream:raw=stream.read()
            assert hashlib.sha256(raw).hexdigest()==source['source_raw_sha256']
            examples,summary=extract_aligned(json.loads(raw),source['episode_id']);del raw
            folder=output/'aligned';public=write_gzip(folder/'public'/f"{source['episode_id']}.jsonl.gz",(a for a,t in examples))
            targets=write_gzip(folder/'targets'/f"{source['episode_id']}.jsonl.gz",(t for a,t in examples))
            row={'episode_id':source['episode_id'],'partition':'test','source':source,'status':'aligned','summary':summary,'public':public,'targets':targets}
            frames=read_bo3(ROOT,row,decks);scores={}
            for variant,model in models.items():
                metrics=evaluate_bo3(model,frames,variant,2026111503)
                metrics['hand_calibration']=hand_calibration_bo3(model,frames,variant,2026111503,selection['diagnostics'])
                fractions=np.asarray(metrics['value_class_fraction']);metrics['prior_value_nll']=float(-np.dot(fractions,np.log(prior)))
                metrics['prior_value_brier']=float(1+(prior**2).sum()-2*np.dot(fractions,prior));scores[variant]=metrics
                metrics['prior_value_calibration_loss_draw_win']=[{'probability':float(prior[k]),'observed_fraction':float(fractions[k]),'frames':metrics['frames']} for k in range(3)]
            rows.append({'episode_id':source['episode_id'],'deck_hashes':source['deck_hashes'],'scores':scores,'aligned_source':row})
        except (ValueError,AssertionError,KeyError) as exc:
            rejected.append({'episode_id':source['episode_id'],'reason':type(exc).__name__+': '+str(exc)[:500],'source':source})
        atomic_json(job/'progress.json',{'at':utcnow(),'case':'HS1_prediction_test','complete':False,'processed_BO3':len(rows)+len(rejected),
            'aligned_BO3':len(rows),'rejected_BO3':len(rejected),'selected_before_test':selected})
    results={}
    for i,variant in enumerate(('state','history')):
        scores=[row['scores'][variant] for row in rows]
        hand=paired_bo3_interval([s['hand_nll']-math.log(16) for s in scores if s['hand_nll'] is not None],2026111505+i*10)
        value=paired_bo3_interval([s['value_nll']-s['prior_value_nll'] for s in scores],2026111506+i*10)
        value_brier=paired_bo3_interval([s['value_brier']-s['prior_value_brier'] for s in scores],2026111509+i*10)
        card=paired_bo3_interval([s['hand_calibration']['metrics']['model']['card_brier']-s['hand_calibration']['metrics']['rule']['card_brier']
            for s in scores if s['hand_calibration']['metrics']['model']['card_brier'] is not None],2026111507+i*10)
        combination=paired_bo3_interval([s['hand_calibration']['metrics']['model']['combination_brier']-s['hand_calibration']['metrics']['rule']['combination_brier']
            for s in scores if s['hand_calibration']['metrics']['model']['combination_brier'] is not None],2026111508+i*10)
        compatible=float(np.mean([s['compatible']/s['frames'] for s in scores])) if scores else 0.
        supported=float(np.mean([s['supported']/s['frames'] for s in scores])) if scores else 0.
        passed=bool(hand and value and card and hand['mean']<=-.01 and hand['CI95'][1]<0 and value['CI95'][1]<0
            and card['mean']<=0 and min(compatible,supported)>=.8 and len(rows)>=p['minimum_aligned_test_BO3'])
        results[variant]={'hand_candidate_classification_NLL_minus_rule_log16':hand,'value_NLL_minus_training_only_class_prior':value,
            'value_Brier_minus_training_only_class_prior':value_brier,
            'unknown_card_Brier_minus_rule':card,'combination_Brier_minus_rule':combination,
            'BO3_balanced_public_proposal_compatible_fraction':compatible,'BO3_balanced_actual_hand_supported_fraction':supported,
            'admission_passed':passed,'selected_by_validation_before_test':variant==selected}
    strata={}
    for row in rows:
        key='|'.join(row['deck_hashes'][str(s)] for s in (0,1));group=strata.setdefault(key,{'BO3':0,'variant_metrics':{v:[] for v in models}});group['BO3']+=1
        for variant in models:group['variant_metrics'][variant].append(row['scores'][variant])
    for group in strata.values():
        for variant,scores in group['variant_metrics'].items():
            group['variant_metrics'][variant]={k:float(np.mean([s[k] for s in scores if s[k] is not None])) if any(s[k] is not None for s in scores) else None for k in ('hand_nll','value_nll','value_brier')}
    complete=len(rows)+len(rejected)==72
    ablation={'hand_NLL_history_minus_state':paired_bo3_interval([r['scores']['history']['hand_nll']-r['scores']['state']['hand_nll'] for r in rows if r['scores']['state']['hand_nll'] is not None and r['scores']['history']['hand_nll'] is not None],2026111525),
        'value_NLL_history_minus_state':paired_bo3_interval([r['scores']['history']['value_nll']-r['scores']['state']['value_nll'] for r in rows],2026111526)}
    result={'at':utcnow(),'case':'HS1_prediction_test','complete':complete,'test_requested_BO3':72,'test_aligned_BO3':len(rows),
        'test_rejected_BO3':len(rejected),'models':results,'selected_variant':selected,'frozen_ablation_diagnostics':ablation,
        'prediction_admission_passed':complete and results[selected]['admission_passed'],
        'new_PPO_decisions':0,'strength_improvement_claimed':False,'champion_updated':False,
        'models_selected_before_test':p['selection'],'no_test_driven_model_or_epoch_selection':True,
        'test_identity_proxies_not_certified_human_aliases':True,'prior_public_metadata_audit_exposure_disclosed':True}
    atomic_json(output/'test-BO3-results.json',{'rows':rows,'rejected':rejected,'deck_strata':strata,'diagnostics':selection['diagnostics']})
    atomic_json(output/'metrics.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for path in output.rglob('*'):
            if path.is_file():archive.write(path,path.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
