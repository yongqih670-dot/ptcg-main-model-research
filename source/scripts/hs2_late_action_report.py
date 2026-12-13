"""Estimate matched gust-target action returns using complete-series clusters."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_sort_control import answer, comparison, read_lanes
from scripts.hs2_late_action_control import PERIODS
from scripts.hs2_late_control import STAGE, STUDY, publish
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study

CONDITIONS=('factual','alternate')
COMPARISONS=('truth_minus_off','truth_minus_A','off_minus_A')


def bootstrap(block,cells, seed):
    rng=np.random.default_rng(seed)
    trials=20000
    boot=np.zeros((trials,)+block.shape[1:])
    strata=defaultdict(list)
    for i,cell in enumerate(cells):
        strata[cell].append(i)
    for ix in strata.values():
        for i in range(0,trials,500):
            group=rng.choice(ix,size=(min(trials-i,500),len(ix)),replace=True)
            boot[i:i+len(group)]+=block[group].sum(axis=1)
    return boot


def summarize(aggregated,samples):
    denominator=aggregated[3]
    keep=samples[:,3]>0.
    if denominator<=0 or not keep.any():
        return None
    b=samples[keep]
    return {'paired_score_difference':float(aggregated[0]/denominator),
            'censoring_inclusive_95':[float(np.quantile(b[:,1]/b[:,3],.025)),
                                      float(np.quantile(b[:,2]/b[:,3],.975))],
            'weighted_root_denominator':float(denominator),'bootstrap_nonempty':int(keep.sum())}


def values(pairs,new,old):
    if new==old:
        return [0.,0.,0.]
    return comparison(pairs,new,old) if pairs else [0.,-1.,1.]


def final_decision(primary,precision,coverage,terminal_coverage):
    changed=primary.get('changed')
    eligible=primary.get('eligible')
    if coverage<precision['factual_min_coverage'] or terminal_coverage<precision['min_terminal_world_pair_fraction']:
        return 'insufficient_native_coverage'
    lo,hi=eligible['censoring_inclusive_95']
    zero=precision['all_eligible_practical_band']
    change_band=precision['changed_root_practical_band']
    if changed:
        d0,d1=changed['censoring_inclusive_95']
        if d0>change_band[1] and lo>zero[1]:
            return 'practical_gain_in_both_estimands'
        if zero[0]<lo<=hi<zero[1] and change_band[0]<d0<=d1<change_band[1]:
            return 'practical_effect_excluded_in_both_estimands'
        return 'insufficient_precision_for_joint_practical_effect'
    return 'no_changed_choices_in_sample'


def run():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][STAGE]
        if phase['status']!='actions_ready_for_readout':
            raise ValueError('Require the terminal state of every prescribed tactical tranche')
        plan=read_json(verify(phase['action_binding']))
        survey=read_lanes(phase['survey'])
        selected=read_lanes(phase['selection'])
        roster=read_json(verify(phase['terminal_roster']))['selected']
        terminal=[r for run in phase['runs'] if run['mode']=='terminal' and 'result' in run for r in read_lanes(run['result'])]
        key=lambda s:(s['case']['source']['task']['id'],s['case']['root']['period'])
        lookup={key(r['selection']):r for r in terminal}
        if len(lookup)!=len(terminal) or set(lookup)!={key(r) for r in roster}:
            raise ValueError('Independent terminal rosters were not completed exactly')
        n=len(survey)
        cells=[(r['task']['opponent'],r['task']['seat']) for r in survey]
        if len(set(cells))!=16 or len(set(Counter(cells).values()))!=1:
            raise ValueError('Final complete frozen A source cohort lost panel/seat balance')
        by_task={row['task']['id']:i for i,row in enumerate(survey)}
        # Source, period, true-hand condition, contrast, all/changed/worst-case, weighted statistics.
        matrix=np.zeros((n,2,2,3,3,4))
        unobserved=np.zeros((n,2,3,4))
        complete=defaultdict(Counter)
        per_cell=defaultdict(Counter)
        explanations=defaultdict(Counter)
        root_summary=[]
        for i,row in enumerate(survey):
            count=Counter(x['period'] for x in row['roots'])
            for j,g in enumerate(PERIODS):
                c=count[g]
                if not c:
                    continue
                complete[g].update(eligible_roots=c,eligible_sources=1)
                per_cell[(g,*cells[i])].update(eligible_roots=c,eligible_sources=1)
                matrix[i,j,:,:,0,3]=c
                matrix[i,j,:,:,2,3]=c
        for result in selected:
            case=result['case']
            task=case['source']['task']
            g=case['root']['period']
            j=PERIODS.index(g)
            i=by_task[task['id']]
            w=case['weight']
            exposure=complete[g]
            cell=per_cell[(g,*cells[i])]
            exposure.update(enrolled=1,enrolled_weight=w)
            cell['sampled']+=1
            last=lookup.get(key(result),{})
            view={'task':task,'root':case['root'],'source_inclusion_weight':w,
                  'status':result['status'],'condition_metrics':{},'unseen_count':result.get('unseen_count')}
            variants=result.get('conditions',{})
            primary_choices={}
            for k,tag in enumerate(CONDITIONS):
                group=(g,tag)
                stats=complete[group]
                stats['enrolled']+=1
                if result['status']!='selection_read' or tag not in variants or variants[tag]['truth_choice'] is None:
                    explanations[group][result.get('reason',result['status'] if result['status']!='selection_read' else 'no_valid_distinct_compatible_rank')]+=1
                    # Registered production-equivalent fallback chooses A in both arms.
                    matrix[i,j,k,:,2,1]-=w
                    matrix[i,j,k,:,2,2]+=w
                    continue
                pick_truth=variants[tag]['truth_choice']
                pick_off=result['off_choice']
                stats.update(covered=1,covered_weight=w,truth_off_changes=pick_truth!=pick_off,
                             truth_A_changes=pick_truth!=0,off_A_changes=pick_off!=0)
                if tag=='factual':
                    cell.update(factual_covered=1,factual_disagreements=pick_truth!=pick_off)
                banks=last.get('terminal_banks',{}).get(tag,[])
                pairs=[pair for bank in banks for pair in bank]
                expected=tag in last.get('selection',{}).get('terminal_conditions',[])
                if expected:
                    stats['terminal_scheduled']+=2*plan['worlds_per_terminal_bank']
                if banks and (len(banks)!=2 or any(len(b)!=plan['worlds_per_terminal_bank'] for b in banks)):
                    raise ValueError('Terminal bank cardinality drift')
                stats['terminal_completed']+=sum(all(a['terminal'] is not None for a in p['arms'].values()) for p in pairs)
                actual=answer(banks) if banks else None
                if actual is not None:
                    stats['confident_candidates']+=1
                    for tag_name,action in (('truth',pick_truth),('off',pick_off),('A',0)):
                        stats[tag_name+('_right' if action==actual else '_wrong')]+=1
                else:
                    stats['reference_uncertain']+=1
                primary_choices[tag]=(pick_truth,actual)
                endpoints=((pick_truth,pick_off),(pick_truth,0),(pick_off,0))
                for l,(new,old) in enumerate(endpoints):
                    delta=values(pairs,new,old)
                    matrix[i,j,k,l,0,:3]+=w*np.array(delta)
                    matrix[i,j,k,l,2,:3]+=w*np.array(delta)
                    if new!=old:
                        matrix[i,j,k,l,1,:3]+=w*np.array(delta)
                        matrix[i,j,k,l,1,3]+=w
                    if tag=='factual' and l==0:
                        count=result['unseen_count']
                        group=0 if count<=2 else 1 if count<=5 else 2
                        unobserved[i,j,group,:3]+=w*np.array(delta)
                        unobserved[i,j,group,3]+=w
                view['condition_metrics'][tag]={'truth':pick_truth,'off':pick_off,'reference':actual,
                   'native_complete_pairs':sum(all(a['terminal'] is not None for a in p['arms'].values()) for p in pairs)}
            if len(primary_choices)==2:
                f,a=(primary_choices[n] for n in CONDITIONS)
                c=complete[(g,'reversal')]
                c.update(two_compatible_hands=1,model_flip=f[0]!=a[0],
                         independent_reference_flip=f[1] is not None and a[1] is not None and f[1]!=a[1],
                         independently_supported_model_flip=f[0]!=a[0] and f[0]==f[1] and a[0]==a[1])
            root_summary.append(view)
        sims=bootstrap(matrix,cells,plan['bootstrap']['seed'])
        total=matrix.sum(axis=0)
        estimates={}
        for j,g in enumerate(PERIODS):
            estimates[g]={}
            for k,t in enumerate(CONDITIONS):
                estimates[g][t]={name:{scope:summarize(total[j,k,l,m],sims[:,j,k,l,m])
                      for m,scope in enumerate(('eligible','changed','unscorable_worst_case'))}
                      for l,name in enumerate(COMPARISONS)}
        factual=complete['late','factual']
        cov=factual['covered']/max(1,factual['enrolled'])
        world_rate=factual['terminal_completed']/max(1,factual['terminal_scheduled'])
        primary=estimates['late']['factual']['truth_minus_off']
        outcome=final_decision(primary,plan['precision'],cov,world_rate)
        difference={}
        for m,scope in enumerate(('eligible','changed')):
            f=sims[:,0,0,0,m]
            e=sims[:,1,0,0,m]
            usable=(f[:,3]>0)&(e[:,3]>0)
            a,b=estimates['late']['factual']['truth_minus_off'][scope],estimates['nonlate']['factual']['truth_minus_off'][scope]
            if usable.any() and a and b:
                f,e=f[usable],e[usable]
                difference[scope]={'point':a['paired_score_difference']-b['paired_score_difference'],
                     '95_interval':[float(np.quantile(f[:,1]/f[:,3]-e[:,2]/e[:,3],.025)),
                                    float(np.quantile(f[:,2]/f[:,3]-e[:,1]/e[:,3],.975))]}
        small=bootstrap(unobserved,cells,plan['bootstrap']['seed'])
        unknown={g:{label:summarize(unobserved.sum(0)[j,k],small[:,j,k]) for k,label in enumerate(('0-2','3-5','6+'))}
                 for j,g in enumerate(PERIODS)}
        coverage={g:{'population':dict(complete[g]),
                     **{k:dict(complete[g,k]) for k in (*CONDITIONS,'reversal')}} for g in PERIODS}
        cell_readout=[]
        for (g,o,seat),counts in sorted(per_cell.items()):
            indices=[i for i,cell in enumerate(cells) if cell==(o,seat)]
            arr=matrix[indices,PERIODS.index(g),0,0,:2,:]
            samples=bootstrap(arr,[(o,seat)]*len(indices),plan['bootstrap']['seed'])
            coverage_count=counts['factual_covered']
            cell_readout.append({'period':g,'opponent':o,'seat':seat,'balanced_BO3':len(indices),**counts,
                 'fraction_sources_with_eligible_root':counts['eligible_sources']/len(indices),
                 'disagreement_fraction_among_covered':[counts['factual_disagreements'],coverage_count],
                 'truth_off_descriptive_only':{
                     scope:summarize(arr.sum(axis=0)[m],samples[:,m]) for m,scope in enumerate(('eligible','changed'))}})
        out=STUDY/'ACTION_READOUT.json'
        atomic_json(out,{'at':utcnow(),'action_binding':phase['action_binding'],'source_receipt':phase['survey'],
           'selection_roster':phase['selection_roster'],'terminal_roster':phase['terminal_roster'],
           'complete_BO3':n,'fixed_source_cell_count':Counter(f'{o}|{s}' for o,s in cells),
           'coverage_and_choices':coverage,'per_opponent_and_seat':cell_readout,
           'unavailable_reasons':{f'{g}|{k}':v for (g,k),v in explanations.items()},
           'estimates':estimates,'late_minus_nonlate':difference,'exploratory_unseen_cards_conditional_on_scoreable':unknown,
           'late_factual_coverage':cov,'late_factual_terminal_complete_fraction':world_rate,
           'decision':outcome,'per_source_root':root_summary})
        phase['action_readout']=ref(out)
        state['budget_used']['new_workspace_artifacts_gib']+=out.stat().st_size/GIB
        publish(state,phase,'actions_reported','Archive the independent forecast and tactical results')
        print(phase['action_readout'],outcome,coverage,primary,flush=True)


if __name__=='__main__':
    run()
