"""Frozen analysis for independent prize calibration and action selection."""
from collections import Counter,defaultdict
import math

import numpy as np

from scripts.hs4_attack_continuity_report import conditional_weights
from scripts.hs4_attack_follow_report import paired_boot

JUDGES=('old','rule')
CHOICES=('A','prior','corrected')


def diff_bounds(a,b):
    lo=(b if b is not None else 0)-(a if a is not None else 1)
    hi=(b if b is not None else 1)-(a if a is not None else 0)
    return (None if a is None or b is None else b-a),lo,hi


def evaluate(rows,census,roster,cfg):
    statistics=cfg['bootstrap']; scores=[]; changed=[]; calibration=[]; source_changes=set()
    terminal_coverage=Counter(); calibrated_cells=Counter(); changed_cells=Counter()
    changed_effects=[]; delta_calibrations=[]
    for row in rows:
        result=row['native']; fact=bool(row['factual_prizes']); cal=defaultdict(list)
        choices={'A':0,'prior':0,'corrected':0}; est=defaultdict(list); ordinal=defaultdict(list)
        if result:
            choices.update({arm:p['index'] for arm,p in result['choice'].items()})
            for arm,bank in result['probability'].items():
                for judge,worlds in bank.items():
                    values=[w for w in worlds if w is not None]
                    if len(values)>=cfg['search']['minimum_selection_each_judge']:
                        cal[arm+'/'+judge]=[float(np.mean(values))]
            if len(cal)==4:
                cal['fact']=[int(fact)]
                calibrated_cells[(row['opponent_id'],row['candidate_seat'])]+=1
                for arm in ('prior','corrected'):
                    p=sum(cal[arm+'/'+j][0] for j in JUDGES)/2
                    cal[arm]=[p]; cal[arm+'/bias']=[p-fact]; cal[arm+'/brier']=[(p-fact)**2]
                    cal['positive/'+arm]=[p] if fact else []
                    cal['negative/'+arm]=[p] if not fact else []
                neutral=cfg.get('blind_comparison_constant')
                shift=cfg.get('baseline_constant_offset')
                if neutral is not None and shift is not None:
                    p=min(1.,max(0.,cal['prior'][0]+shift))
                    cal['constant/brier']=[(neutral-fact)**2]
                    cal['prior_shifted_global/brier']=[(p-fact)**2]
                    cal['corrected/shifted_brier_gain']=[(p-fact)**2-cal['corrected/brier'][0]]
                cal['brier_gain']=[cal['prior/brier'][0]-cal['corrected/brier'][0]]
                cal['prediction_increase']=[cal['corrected'][0]-cal['prior'][0]]
                delta_calibrations.append(cal['prediction_increase'][0])
                calibration.append((row,cal))
        do=bool(choices['corrected'])
        if do:
            source_changes.add(row['source_SHA256']); changed_cells[(row['opponent_id'],row['candidate_seat'])]+=1
        for judge in JUDGES:
            trials=result['terminal'][judge] if result else [[None,None]]*cfg['search']['worlds']
            for a,b in trials:
                d,lo,hi=diff_bounds(a,b)
                for measure,c in (('corrected_vs_A',choices['corrected']),('prior_vs_A',choices['prior']),
                                  ('corrected_vs_prior',choices['corrected']-choices['prior'])):
                    if not c:
                        v,lower,upper=0.,0.,0.
                    elif c>0:
                        v,lower,upper=d,lo,hi
                    else:
                        v,lower,upper=None if d is None else -d,-hi,-lo
                    est[measure].append(v); est[measure+'/lo'].append(lower); est[measure+'/hi'].append(upper)
                    est[measure+'/'+judge].append(v)
                if do:
                    ordinal['mixed'].append(d); ordinal[judge].append(d)
                    ordinal['lo'].append(lo); ordinal['hi'].append(hi)
                    terminal_coverage['assigned']+=1; terminal_coverage['valid']+=d is not None
        if do:
            changed.append((row,ordinal)); valid=[d for d in ordinal['mixed'] if d is not None]
            if valid:
                changed_effects.append(float(np.mean(valid)))
        scores.append((row,est))
    def group(records):
        labels=sorted({key for _,obs in records for key in obs})
        return paired_boot(records,conditional_weights(census,[r for r,_ in records],roster),labels,statistics)
    cal=group(calibration); ch=group(changed); weighted=group(scores)
    frequency=[(r,{'any_public_trigger':[int(bool(r['opportunities']))],
                   'representative_policy_change':[int(r['source_SHA256'] in source_changes)]}) for r in census]
    full_weights={cell:roster['opponent_weights'][cell[0]]/2 for cell in
                  {(r['opponent_id'],r['candidate_seat']) for r in census}}
    exposure=paired_boot(frequency,full_weights,['any_public_trigger','representative_policy_change'],statistics)
    return {'calibration':cal,'factual_calibration_source_BO3':len(calibration),'calibrated_source_cells':len(calibrated_cells),
            'calibrated_by_seat':{seat:sum(n for (_,i),n in calibrated_cells.items() if i==seat) for seat in (0,1)},
            'calibration_paired_change_variance':float(np.var(delta_calibrations,ddof=1)) if len(delta_calibrations)>1 else None,
            'selection':{'changed_source_BO3':len(changed),'by_opponent':len({opp for opp,_ in changed_cells}),
                         'by_seat':{seat:sum(n for (_,i),n in changed_cells.items() if i==seat) for seat in (0,1)},
                         'point_and_CI_changed':ch,'CI95_conservative':([ch['lo']['CI95'][0],ch['hi']['CI95'][1]]
                              if ch and ch['lo']['CI95'] and ch['hi']['CI95'] else None),
                         'all_opportunities':weighted,'changed_terminal_coverage':terminal_coverage['valid']/max(1,terminal_coverage['assigned']),
                         'changed_sample_variance':float(np.var(changed_effects,ddof=1)) if len(changed_effects)>1 else None},
             'exposure':exposure,'source_BO3':len(census),'paired_trigger_BO3':len(rows)}


def size_plan(report,calibration_data,maximum_by_storage):
    selection=report['selection']; roots=report['exposure']['representative_policy_change']['CI95']; av=selection['changed_sample_variance']
    tc=report['exposure']['any_public_trigger']['CI95']; cv=report['calibration_paired_change_variance']
    if report['factual_calibration_source_BO3']<30 or cv is None or not tc or tc[0]<=0:
        return {'plan_viable':False,'reason':'Insufficient preexisting calibration sources for an independent comparison'}
    aim_cal=.075; aim_action=.025; quantile=1.959963985+.841621234
    workable=selection['changed_source_BO3']>=12 and av is not None and roots and roots[0]>0
    required_change=max(30,math.ceil(av*(quantile/aim_action)**2)) if workable else None
    required_cal=max(100,math.ceil(cv*(quantile/aim_cal)**2))
    desired=math.ceil(max(2048,required_change/roots[0] if workable else 0,required_cal/tc[0])/16)*16
    # A smaller independent cohort still estimates both endpoints and establishes a negative result when their intervals permit.
    # If an interval lacks power at the target effect, it cannot furnish an advancement decision.
    ceiling=math.floor(maximum_by_storage/16)*16
    fixed=min(desired,ceiling)
    c=calibration_data['all']
    bias=c['mean/candidate_bias']; residual=abs(bias['point'])-.15
    early=fixed
    if residual>0 and bias['CI95']:
        sigma=(bias['CI95'][1]-bias['CI95'][0])*math.sqrt(calibration_data['development_BO3'])/(2*1.959963985)
        negative_sources=max(100,math.ceil(sigma**2*(quantile/residual)**2))/tc[0]
        early=min(fixed,math.ceil(max(2048,negative_sources)/1024)*1024)
    return {'plan_viable':fixed>=2048,'minimum_complete_sources':2048,'required_changed_BO3_for_80pct_power':required_change,
            'required_calibrated_BO3_for_80pct_power':required_cal,'target_power':.8,
            'target_effects':{'calibration_gain':aim_cal,'terminal_gain':aim_action},'projected_desired_sources':desired,
            'fixed_sources':fixed,'first_joint_readout_sources':early,'ceiling_by_budget':ceiling,
            'full_power_funded':bool(workable and fixed>=desired),
            'planning_change_rate_lower':roots[0] if roots else None,'planning_trigger_rate_lower':tc[0],
            'preregistered_early_stop':'Negative calibration only. Open both outcomes after the fixed first cohort. Stop only if the '
                 'two-sided 95 percent bias CI excludes the whole allowed calibration range. Interim cannot authorize promotion.',
            'constant':c['factual']['point'],'constant_offset_from_development':c['factual']['point']-c['mean/original']['point']}


def gates(result,thresholds):
    c=result['calibration']; s=result['selection']; ci=s['CI95_conservative']; scored=s['point_and_CI_changed']
    prize=lambda name:c.get(name,{}).get('point')
    outcome=lambda name:scored.get(name,{}).get('point')
    bias=prize('corrected/bias')
    seat=lambda table,i:table.get(i,table.get(str(i),0))
    return {'calibration':{
        'whole_source_coverage':result['factual_calibration_source_BO3']>=thresholds['minimum_calibration_sources']
               and all(seat(result['calibrated_by_seat'],i)>=thresholds['minimum_calibration_per_seat'] for i in (0,1)),
        'absolute_bias':bias is not None and abs(bias)<=thresholds['max_absolute_bias'],
        'bias_improves_over_original':bias is not None and abs(bias)<abs(prize('prior/bias')),
        'brier_improves_over_original':(prize('brier_gain') or 0)>0,
        'discrimination':prize('positive/corrected') is not None and prize('negative/corrected') is not None
               and prize('positive/corrected')>prize('negative/corrected')},
        'action_selection':{
        'whole_source_coverage':s['changed_source_BO3']>=thresholds['minimum_changed_sources']
               and s['by_opponent']>=thresholds['minimum_changed_opponents'] and
               all(seat(s['by_seat'],i)>=thresholds['minimum_changed_per_seat'] for i in (0,1)),
        'terminal_coverage':s['changed_terminal_coverage']>=thresholds['minimum_terminal_coverage'],
        'practical_gain':(outcome('mixed') or 0)>=thresholds['min_changed_terminal_gain'],
        'conservative_lower_95CI':bool(ci and ci[0]>0),
        'both_judges_positive':all((outcome(j) or 0)>0 for j in JUDGES)}}
