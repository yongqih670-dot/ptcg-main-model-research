"""Frozen independent whole-BO3 stratified bootstrap; no model selection."""
from pathlib import Path
import json,os,sys,zipfile
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def compare(rows,spec):
    rng=np.random.default_rng(spec['bootstrap_seed']);count=spec['bootstrap_complete_BO3_replicates'];assert count==20000
    samples=np.zeros(count,dtype=np.float64);point=0.
    assert spec['minimum_score_gain']==.05 and spec['confidence_level']==.95 and spec['paired_environment_claim'] is False
    for opponent,weight in spec['opponent_weights'].items():
        for seat in [0,1]:
            left=np.array([r['score'] for r in rows if r['candidate_id']==spec['left_policy'] and r['opponent_id']==opponent and r['learner_seat']==seat],dtype=np.float64)
            right=np.array([r['score'] for r in rows if r['candidate_id']==spec['right_policy'] and r['opponent_id']==opponent and r['learner_seat']==seat],dtype=np.float64)
            assert len(left)>0 and len(right)>0
            point+=weight*.5*(left.mean()-right.mean())
            for offset in range(0,count,500):
                n=min(500,count-offset)
                samples[offset:offset+n]+=weight*.5*(left[rng.integers(len(left),size=(n,len(left)))].mean(1)-right[rng.integers(len(right),size=(n,len(right)))].mean(1))
    low,high=np.quantile(samples,[.025,.975]);passed=point>=.05 and low>0
    return {'point_score_gain':float(point),'CI95':[float(low),float(high)],'gain_at_least0_05_and_lower_above0':bool(passed),
            'bootstrap_replicates':count,'seed':spec['bootstrap_seed'],'complete_BO3_resampled_independently_within_each_opponent_and_physical_seat':True,'environment_pairing_claimed':False}


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert os.environ['CUDA_VISIBLE_DEVICES']==''
    protocol_path=ROOT/p['analysis']['path'];assert sha256(protocol_path)==p['analysis']['sha256'];analysis=read_json(protocol_path)
    rows=read_json(ROOT/p['scores']['path']);assert sha256(ROOT/p['scores']['path'])==p['scores']['sha256']
    assert len({r['series_id'] for r in rows})==len(rows)
    cells={}
    for cell in analysis['frozen_cell_definitions']:
        values=[r for r in rows if r['candidate_id']==cell['candidate_id'] and r['opponent_id']==cell['opponent_id']]
        assert len(values)==cell['series_count'] and sum(r['learner_seat']==0 for r in values)==sum(r['learner_seat']==1 for r in values)==len(values)//2
        cells[cell['cell_id']]={'BO3':len(values),'wins':sum(r['result']=='win' for r in values),'draws':sum(r['result']=='draw' for r in values),
            'losses':sum(r['result']=='loss' for r in values),'errors':sum(r['result']=='error' for r in values),'mean_score_with_errors_as_losses':float(np.mean([r['score'] for r in values])),
            'invalid_actions':sum(r['invalid_actions'] for r in values),'random_fallbacks':sum(r['random_fallbacks'] for r in values),'timeouts':sum(r['timeouts'] for r in values)}
    assert len(rows)==sum(c['series_count'] for c in analysis['frozen_cell_definitions'])
    comparisons={name:compare(rows,spec) for name,spec in analysis['comparisons'].items()}
    primary=comparisons[analysis['primary_comparison']];reliable=all(not c['errors'] and not c['invalid_actions'] and not c['random_fallbacks'] and not c['timeouts'] for c in cells.values())
    for comparison in comparisons.values():comparison['eligible_for_frozen_strength_gate']=reliable
    classification='invalid_reliability' if not reliable else 'improved_on_frozen_primary_panel' if primary['gain_at_least0_05_and_lower_above0'] else 'regressed_on_frozen_primary_panel' if primary['CI95'][1]<0 else 'inconclusive'
    actual_complete=sum(r['result']!='error' and r['statuses']==['DONE','DONE'] for r in rows)
    result={'at':utcnow(),'complete':True,'classification':classification,'actual_complete_BO3':actual_complete,
        'actual_frozen_result_slots':len(rows),'retained_error_slots':sum(r['result']=='error' for r in rows),
        'all_frozen_cells_and_seat_counts_exact':True,'invalid_reliability_prevents_strength_claim':not reliable,
        'all_BO3_reliable':reliable,'cells':cells,'comparisons':comparisons,'primary_comparison':analysis['primary_comparison'],
        'all_nonprimary_comparisons_descriptive_only':True,'no_sample_extension_checkpoint_selection_or_champion_promotion':True,
        'scope':'New native BO3 on exact pairs held out only from current PPO; prior project/teacher/archetype overlap is disclosed by frozen protocol. No final-pool, deployment, submission or unseen-lineage claim.',
        'frozen_analysis':p['analysis'],'actual_scores':p['scores'],'offline_teacher_test_separate_and_not_a_win_rate':True}
    if p.get('correction_protocol'):
        for key in ['correction_protocol','correction_provenance']:
            binding=p[key];assert sha256(ROOT/binding['path'])==binding['sha256'];result[key]=binding
        result.update(original_invalid_analysis=p['original_invalid_analysis'],
            corrective_reanalysis_after_known_CD_and_offline_results=True,
            original_secondary_PPO_comparisons_remain_descriptive=True,
            only_original240_baseline_error_slots_rerun=True,original6560_valid_rows_reused_unchanged=True)
    if p.get('exploratory_PPO_comparisons'):
        binding=p['exploratory_PPO_comparisons'];assert sha256(ROOT/binding['path'])==binding['sha256'];diagnosis=read_json(ROOT/binding['path'])
        result['exploratory_PPO_comparisons']={name:{**compare(rows,spec),'descriptive_posthoc_only':True,
            'eligible_for_original_primary_gate':False} for name,spec in diagnosis['comparisons'].items()}
        result['exploratory_PPO_protocol']=binding
    folder=ROOT/p['output_folder'];folder.mkdir(parents=True,exist_ok=True);atomic_json(folder/'FROZEN_NATIVE_COMPARISON_RESULTS.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:z.write(folder/'FROZEN_NATIVE_COMPARISON_RESULTS.json',(folder/'FROZEN_NATIVE_COMPARISON_RESULTS.json').relative_to(ROOT).as_posix())


if __name__=='__main__':main()
