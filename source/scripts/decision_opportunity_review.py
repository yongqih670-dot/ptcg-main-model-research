"""Audit development labels by source BO3 and apply the frozen reliability gate."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.decision_opportunity_setup import STUDY
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle


def interval(rows,fields,value_key,weight_key=None):
    """Resample source BO3; fall back to seat strata if an exact cell has <2."""
    if not rows:
        return None
    cells=defaultdict(list)
    for i,row in enumerate(rows):cells[row['seat'],row['opponent']].append(i)
    use_cells=all(len(v)>=2 for v in cells.values())
    groups=defaultdict(list)
    for i,row in enumerate(rows):groups[(row['seat'],row['opponent']) if use_cells else row['seat']].append(i)
    values=np.array([r[value_key] for r in rows],dtype=float)
    weight=np.array([r[weight_key] for r in rows],dtype=float) if weight_key else np.ones(len(rows))
    rng=np.random.default_rng(20261202025)
    idx=np.concatenate([rng.choice(g,size=(12000,len(g)),replace=True) for g in groups.values()],axis=1)
    distribution=(values[idx]*weight[idx][:,:,None]).sum(axis=1)/weight[idx].sum(axis=1)[:,None]
    points=np.average(values,axis=0,weights=weight)
    return {'sources':len(rows),'stratification':'opponent x physical seat' if use_cells else 'physical seat; sparse opponent cells retained in the point estimate',
            'point':{name:float(p) for name,p in zip(fields,points,strict=True)},
            'central_95':np.quantile(distribution[:,0],[.025,.975]).tolist(),
            'censoring_inclusive_95':[float(np.quantile(distribution[:,1],.025)),float(np.quantile(distribution[:,2],.975))]}


def summary(rows):
    from statistics import mean
    if len({r['source_trace_sha256'] for r in rows})!=len(rows):
        raise ValueError('The development rows repeat a complete source')
    judges=('old','learned'); utilities=('public_vs_off','hand_vs_public','hand_vs_off')
    classes=Counter(); source_classes=Counter(); rep_classes=Counter(); rep_count=0; interactions=Counter(); routes=Counter()
    calibration={j:[] for j in judges}; score={k:{j:[] for j in judges} for k in utilities}
    covered=0; terminals=total=0; world_unsupported=0; panel=defaultdict(Counter)
    for row in rows:
        roots=row['roots'];cell={'seat':row['task']['seat'],'opponent':row['task']['opponent']}
        kinds={r.get('classification','uncertain') for r in roots} or {'uncertain'}
        source_classes.update(kinds);panel[cell['opponent']].update(kinds)
        routes['sources_with_legal_candidate']+=row['candidate_prompt_count']>0
        routes['candidate_prompts']+=row['candidate_prompt_count']; routes['all_factual_prompts']+=row['all_prompt_count']
        routes['DH1_vs_A_exact_action_differences']+=row['original_A_diff_count']
        for root in roots:
            is_rep=root['sample']=='representative'; cls=root.get('classification','uncertain')
            classes[cls]+=1
            if is_rep:
                rep_count+=1;rep_classes[cls]+=1
            if root['status']!='scored':
                routes[root['status']]+=1
                if is_rep and root['pool']:
                    for metric in utilities:
                        for judge in judges:
                            score[metric][judge].append({**cell,'weight':root['pool'],'diff':[0.,0.,0.],'switched':False})
                continue
            if is_rep:covered+=1
            terminals+=root['score_terminal'];total+=root['score_total'];world_unsupported+=root['unsupported_worlds']
            h0,h1=root['hands']; interactions['sampled_public_policy_switch']+=root['selection_public']!=0
            interactions['sampled_hand_policy_switch_any']+=h0['pick']!=0 or h1['pick']!=0
            interactions['different_sampled_hands_which_select_different_actions']+=h0['hand_sha256']!=h1['hand_sha256'] and h0['pick']!=h1['pick']
            if is_rep:
                for metric in utilities:
                    switched={'public_vs_off':root['selection_public']!=0,'hand_vs_public':any(h['pick']!=root['selection_public'] for h in root['hands']),
                              'hand_vs_off':any(h['pick']!=0 for h in root['hands'])}[metric]
                    for judge in judges:
                        score[metric][judge].append({**cell,'weight':root['pool'],'switched':switched,
                            'diff':[mean(h[metric][judge][i] for h in root['hands']) for i in range(3)]})
        for judge in judges:
            measured=[r for r in roots if r.get('calibration',{}).get(judge,{}).get('risk') is not None]
            if not measured:
                continue
            facts=[r['factual_next_opp_prize'] for r in measured]
            risk=[r['calibration'][judge]['risk'] for r in measured]
            ok=[r['calibration'][judge]['answered_worlds']/8 for r in measured]
            calibration[judge].append({**cell,'factual':mean(facts),'simulated':mean(risk),'root_count':len(measured),
                'mean_squared_probability_error':mean((a-b)**2 for a,b in zip(facts,risk,strict=True)),
                'diff':[mean(b-a for a,b in zip(facts,risk,strict=True)),mean(b*f-a for a,b,f in zip(facts,risk,ok,strict=True)),
                        mean(b*f+1-f-a for a,b,f in zip(facts,risk,ok,strict=True))]})
    reliability={}
    for key,pop in calibration.items():
        if not pop:
            reliability[key]=None;continue
        result=interval(pop,('bias','bias_censoring_lower','bias_censoring_upper'),'diff')
        result.update(factual_next_opp_prize=mean(a['factual'] for a in pop),simulated_next_opp_prize=mean(a['simulated'] for a in pop),
            mean_squared_probability_error=mean(a['mean_squared_probability_error'] for a in pop),
            checked_roots=sum(a['root_count'] for a in pop))
        reliability[key]=result
    outcomes={k:{j:{'all_eligible_with_abstention':interval(score[k][j],('gain','lower','upper'),'diff','weight'),
                  'switched_only':interval([r for r in score[k][j] if r['switched']],('gain','lower','upper'),'diff')} for j in judges} for k in utilities}
    return {'sources':len(rows),'counts':dict(routes),'classes_at_tested_roots':dict(classes),'representative_classes':dict(rep_classes),
            'sources_with_confirmed_category':dict(source_classes),'per_100_BO3_lower_bound_from_tested_roots':{k:100*v/len(rows) for k,v in source_classes.items()},
            'representative_roots':rep_count,'covered_representative_roots':covered,'terminal_labels':terminals,'required_terminal_labels':total,
            'unsupported_native_worlds':world_unsupported,'nominal_switches':dict(interactions),'judge_factual_calibration':reliability,
            'independent_scores_by_judge':outcomes,'per_opponent_sources_by_tested_category':{k:dict(v) for k,v in panel.items()}}


def decision(data,thresholds):
    judges=data['judge_factual_calibration']; n=data['sources']; valid=[r for r in judges.values() if r]
    floor=thresholds['minimum_factual_sources']; band=thresholds['maximum_factual_calibration_absolute_bias']
    outside=[r for r in valid if r['sources']>=floor and (r['censoring_inclusive_95'][1]<-band or r['censoring_inclusive_95'][0]>band)]
    if len(outside)==2:
        return 'stop','Both frozen continuation judges fail factual next-opponent prize calibration, with censoring-inclusive 95% intervals outside the frozen practical band.'
    if n<64:
        return 'extend','Continue balanced development sources to the frozen upper bound unless both continuation judges clearly fail the calibration guard.'
    adequate=(len(valid)==2 and all(r['sources']>=floor and abs(r['point']['bias'])<=band for r in valid)
         and data['covered_representative_roots']/n>=thresholds['minimum_valid_representative_fraction']
         and data['required_terminal_labels'] and data['terminal_labels']/data['required_terminal_labels']>=thresholds['minimum_completed_terminal_fraction'])
    if not adequate:
        return 'stop','The fixed development budget ended before the frozen reliability requirements were met.'
    possible=[]
    for kind,metric in (('public_gain','public_vs_off'),('hand_flip','hand_vs_public')):
        results=list(data['independent_scores_by_judge'][metric].values())
        if (data['sources_with_confirmed_category'].get(kind,0)>=12 and all(r['all_eligible_with_abstention'] and r['switched_only']
                and r['switched_only']['point']['gain']>=.025 and r['all_eligible_with_abstention']['point']['gain']>=.0025
                and r['all_eligible_with_abstention']['censoring_inclusive_95'][0]>0 for r in results)):
            possible.append((min(r['all_eligible_with_abstention']['censoring_inclusive_95'][0] for r in results),kind))
    if not possible:
        return 'stop','The independent development score and coverage gates did not establish one practical action correction.'
    selected=max(possible,key=lambda item:(item[0],item[1]=='public_gain'))[1]
    return selected,'Freeze one correction for the separately preregistered independent validation.'


def review():
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state); h=state['forward_phases']['DH2']
        if h['status']!='development_complete':
            raise ValueError('Read the registered cohort only after complete native scoring')
        inputs=[row['result'] for row in h['runs'] if row['mode']=='development' and row.get('result')]
        rows=[];thresholds=None
        for i,source in enumerate(inputs):
            m=read_json(verify(source));rows.extend(map(json.loads,verify(m['journal']).read_text(encoding='utf-8').splitlines()))
            path=verify(source).parent/'DEVELOPMENT_PLAN.json'; band=read_json(path)['judge_admission']
            if thresholds is not None and band!=thresholds:raise ValueError('Development extension changed the gate')
            thresholds=band
        data=summary(rows); branch,reason=decision(data,thresholds)
        output=STUDY/f'DEVELOPMENT_REVIEW_{len(rows):03d}.json'
        spent={k:v-h['baseline_budget_used'].get(k,0) for k,v in state['budget_used'].items() if type(v) in (int,float)}
        atomic_json(output,{'at':utcnow(),'preregistration':h['protocol'],'historical_native_probe':h['native_probe'],
            'live_native_witness':h['live_witness'],'development_sources':inputs,'study_runtime':ref(Path(__file__).resolve()),
            'results':data,'frozen_thresholds':thresholds,'outcome':branch,'decision_reason':reason,
            'CPU_seconds_review':time.monotonic()-started,'budget_delta_before_review':spent,
            'scientific_training_steps':0,'independent_blind_sources_opened':0,'formal_BO3':0})
        h['development_review']=ref(output)
        h['status']='development_extend' if branch=='extend' else 'closed_no_validated_candidate' if branch=='stop' else 'training_branch_selected'
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=output.stat().st_size/2**30
        state.update(current_phase='DH2_'+h['status'].upper(),next_action=reason)
        save(state);latest=read_json(AUTONOMY/'latest-continuation.json');latest['DH2']=h;atomic_json(AUTONOMY/'latest-continuation.json',latest)
        print(json.dumps({'outcome':branch,'receipt':h['development_review'],'sources':data['sources'],'judge':data['judge_factual_calibration']}),flush=True)


if __name__=='__main__':
    review()
