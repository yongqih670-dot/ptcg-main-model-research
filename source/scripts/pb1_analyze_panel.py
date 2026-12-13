"""Independent whole-BO3 stratified bootstrap for a frozen PB1 CPU panel."""
from pathlib import Path
import argparse
from collections import Counter
import json
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow


def grouped(config,rows):
    cells={cell['cell_id']:cell for cell in config['matchups']}
    if len(cells)!=len(config['matchups']):raise ValueError('Duplicate frozen panel cell')
    if len({row['series_id'] for row in rows})!=len(rows):raise ValueError('Repeated complete BO3')
    if len(rows)!=config['series_count']:raise ValueError('No partial-panel inference')
    result={}
    offset=0
    ids=set()
    for cell in config['matchups']:
        n=cell['series_count']
        if type(n) is not int or n<=0 or n%2:raise ValueError('Each frozen cell must balance physical seats')
        for sid in range(offset,offset+n):ids.add((sid,cell['cell_id'],sid%2))
        offset+=n
    if offset!=config['series_count']:raise ValueError('Panel target differs from cells')
    for row in rows:
        if (row['series_id'],row['cell_id'],row['candidate_seat']) not in ids:raise ValueError('A BO3 moved between frozen cell/seat strata')
        if (row['result'] not in ('win','loss','draw') or row['statuses']!=['DONE','DONE']
                or row['policy_invalid_count'] or row['internal_random_fallback_count']):
            raise ValueError('Invalid experiments must retain failures; no strength conclusion')
        cell=cells[row['cell_id']]
        key=(cell['candidate_id'],cell['opponent_id'],row['candidate_seat'])
        result.setdefault(key,[]).append(1. if row['result']=='win' else .5 if row['result']=='draw' else 0.)
    for cell in cells.values():
        for seat in (0,1):
            key=(cell['candidate_id'],cell['opponent_id'],seat)
            if len(result.get(key,[]))!=cell['series_count']//2:raise ValueError('Frozen cell has missing or overlapping strata')
    return {key:np.asarray(value,dtype=np.float64) for key,value in result.items()}


def compare(groups,spec):
    if (spec.get('bootstrap_complete_BO3_replicates')!=20000 or spec.get('minimum_score_gain')!=.05
            or spec.get('confidence_level')!=.95 or spec.get('paired_environment_claim') is not False):
        raise ValueError('Frozen independent BO3 inference gates changed')
    weights=spec['opponent_weights']
    if (not weights or any(type(w) not in (float,int) or not 0<w<=1 for w in weights.values())
            or abs(sum(weights.values())-1)>1e-9):raise ValueError('Frozen comparison weights must sum to one')
    rng=np.random.default_rng(spec['bootstrap_seed'])
    observed={}
    bootstrap={}
    for label,policy in [('left',spec['left_policy']),('right',spec['right_policy'])]:
        estimate=0.;draws=np.zeros(20000)
        for opponent,weight in weights.items():
            for seat in (0,1):
                values=groups.get((policy,opponent,seat))
                if values is None or not len(values):raise ValueError('A fixed comparison stratum is missing')
                if values.ndim!=1 or not np.isin(values,[0.,.5,1.]).all():
                    raise ValueError('Only actual whole BO3 win/draw/loss scores may be resampled')
                estimate+=weight*.5*float(values.mean())
                # Independently resample complete BO3s within opponent and
                # physical seat. Equal index numbers do not imply pairing.
                block=values[rng.integers(0,len(values),size=(20000,len(values)))].mean(axis=1)
                draws+=weight*.5*block
        observed[label]=estimate
        bootstrap[label]=draws
    gain=observed['left']-observed['right']
    low,high=np.quantile(bootstrap['left']-bootstrap['right'],[.025,.975]).tolist()
    classification='improved' if gain>=.05 and low>0 else 'regressed' if high<0 else 'inconclusive'
    return {'left_policy':spec['left_policy'],'right_policy':spec['right_policy'],
        'left_score':observed['left'],'right_score':observed['right'],'score_gain':gain,
        '95pct_complete_BO3_bootstrap_CI':[low,high],'classification':classification,
        'frozen_opponent_weights':weights,'complete_BO3_bootstrap_replicates':20000,
        'independent_policy_draws':True,'paired_environment_replay_claimed':False,
        'minimum_score_gain':.05,'95pct_lower_bound_must_exceed':0.,'append_samples_or_select_checkpoints':False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError('Immutable analysis only')
    run=args.run.resolve()
    config=read_json(run/'config.json')
    metrics=read_json(run/'metrics.json')
    if (config.get('forward_phase')!='PB1' or config.get('PB1_role')!='evaluation'
            or metrics.get('complete') is not True or not metrics.get('all_recorded_BO3_reliable')):
        raise ValueError('Only a fully completed reliable frozen PB1 panel may be analyzed')
    protocol_ref=config['PB1_frozen_analysis_protocol']
    protocol_path=ROOT/protocol_ref['path']
    if sha256(protocol_path)!=protocol_ref['sha256']:raise ValueError('Pre-model-outcome inference protocol changed')
    protocol=read_json(protocol_path)
    if protocol['evaluation_case']!=config['PB1_evaluation_case']:raise ValueError('Analysis case differs')
    if protocol['frozen_cell_definitions']!=[{k:cell[k] for k in ('cell_id','candidate_id','opponent_id','series_count')} for cell in config['matchups']]:
        raise ValueError('Actual sample sizes/policies differ from the frozen inference protocol')
    rows=read_series(run/'series.jsonl')
    groups=grouped(config,rows)
    comparisons={name:compare(groups,spec) for name,spec in protocol['comparisons'].items()}
    cells={}
    for cell in config['matchups']:
        subset=[row for row in rows if row['cell_id']==cell['cell_id']]
        counts=Counter(row['result'] for row in subset)
        cells[cell['cell_id']]={'complete_BO3':len(subset),'wins':counts['win'],'draws':counts['draw'],
            'losses':counts['loss'],'score':(counts['win']+.5*counts['draw'])/len(subset),
            'pure_win_rate':counts['win']/len(subset),'candidate_id':cell['candidate_id'],
            'opponent_id':cell['opponent_id'],'archetype':cell['archetype'],
            'overlaps_PPO_training_opponents':cell['overlaps_PPO_training_opponents']}
    archetypes={}
    for cell in cells.values():
        archetypes.setdefault(cell['candidate_id'],{}).setdefault(cell['archetype'],[]).append(cell)
    macro={}
    for policy,by_archetype in archetypes.items():
        per={name:{'score':sum(row['score'] for row in group)/len(group),
                   'pure_win_rate':sum(row['pure_win_rate'] for row in group)/len(group),
                   'actual_policy_plus_deck_cells':len(group)} for name,group in by_archetype.items()}
        macro[policy]={'per_archetype':per,'archetype_equal_score':sum(row['score'] for row in per.values())/len(per),
                       'archetype_equal_pure_win_rate':sum(row['pure_win_rate'] for row in per.values())/len(per)}
    atomic_json(args.output,{'at':utcnow(),'complete':True,'source_run_id':run.name,
        'config_sha256':sha256(run/'config.json'),'full_results_sha256':sha256(run/'series.jsonl'),
        'frozen_analysis_protocol':protocol_ref,'comparisons':comparisons,'cells':cells,'archetype_equal_summary':macro,
        'primary_comparison':protocol['primary_comparison'],'secondary_comparisons_descriptive_only':True,
        'champion_promotion_or_submission_authorized':False,'paired_environment_claimed':False})
    print(json.dumps(comparisons,ensure_ascii=False))


if __name__=='__main__':main()
