"""Clustered estimates and mechanism gates for the exact-route audit."""
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_retaliation_control import AUDIT
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle,original_archive


def identity(row):
    return row['domain'],row['source_SHA256']


def accumulate(row,audited):
    out=defaultdict(lambda:np.zeros(2))
    def plus(name,point,weight,mass=1.):
        for domain in ('all',row['domain']):
            out[f'{domain}/{name}']+=np.array([point,mass])*weight
    for root in row['roots']:
        w=root['weight']; y=float(root['factual']); old=root['old_root_probability']
        plus('fact/all',y,w); plus('old/forecast_coverage',old is not None,w)
        if old is None:
            continue
        plus('paired/fact',y,w); plus('paired/old',old,w)
        plus('paired/underprediction',y-old,w); plus('paired/Brier',(y-old)**2,w)
    for root in audited.get('roots',[]):
        w=root['weight']/root['audit_inclusion_probability']; cls=root['class']
        complete=root['anchor_status']=='complete'; hist=root['historical_label_agreement']
        plus('audit/label_agrees',hist,w); plus('audit/anchor',complete,w)
        plus('audit/current_hand_support',root['A_root_current_hand_supported'],w)
        if root.get('factual_entry_prizes') is not None:
            plus('audit/literal_vs_net_agree',(root['literal_prize_to_hand']>0)==(root['factual_entry_prizes']>0),w)
            plus('audit/prefix_prize',root['factual_prior_prizes']>0,w)
        support=root.get('public_start_resources',{})
        if support.get('relevant_cards'):
            plus('audit/public_world_required_resources_present',support['supported_worlds']/support['worlds'],w)
        if not complete:
            continue
        anchor=root['anchored']; y=float(root['factual_entry_prizes']>0); exact=anchor['exact']; n=len(exact)
        if not n:
            continue
        for i,item in enumerate(exact):
            t=item['teacher']; matched=t['status']=='matched'; old=item['old']; p=anchor['permuted'][i]
            plus('audit/route_matched',matched,w/n); plus('class/'+cls+'/route_matched',matched,w/n)
            if not matched:
                plus('audit/mismatch_after_shuffle_or_coin',bool({0,22}&set(t['stochastic_before_divergence'])),w/n)
            if old is not None:
                plus('anchor/exact_old',old>0,w/n); plus('anchor/fact',y,w/n)
                plus('anchor/exact_underprediction',y-float(old>0),w/n)
                if p is not None:
                    plus('anchor/draw_order_effect',float(old>0)-float(p>0),w/n)
                repaired=anchor['public_repaired']
                if p is not None and repaired and repaired[i] is not None:
                    plus('anchor/deck_and_prize_proposal_effect',float(p>0)-float(repaired[i]>0),w/n)
            if cls=='miss' and y:
                plus('miss/positive_exact_teacher_coverage',matched,w/n)
                if matched and old is not None:
                    failed=not old>0
                    plus('miss/old_misses_exact_teacher_win',failed,w/n)
                    if failed and t.get('first'):
                        family=t['first']['factual']; rescue=item['first_divergence_rescue']
                        plus('miss/first_rescue_rate',rescue is not None and rescue>0,w/n)
                        plus('family/'+family,1.,w/n)
                        if rescue is not None:
                            plus('family_rescue/'+family,rescue>0,w/n)
        for p in anchor['value_pairs']:
            a,b=p['teacher'],p['old']; vw=w/len(anchor['value_pairs'])
            usable=a is not None and b is not None and a[1] is not None and b[1] is not None
            plus('value/terminal_usable',usable,vw)
            if usable:
                real=a[1]-b[1]; estimated=a[0]-b[0]
                plus('value/gap_MSE',(real-estimated)**2,vw)
                if real:
                    plus('value/direction_agrees',.5 if abs(estimated)<1e-10 else float(real*estimated>0),vw)
    return out


def estimates(population,audit,weights,decision):
    lookup={identity(row):row for row in audit}
    blocks=[accumulate(row,lookup.get(identity(row),{})) for row in population]
    tags=sorted(set().union(*blocks)); pack=np.asarray([[row.get(tag,np.zeros(2)) for tag in tags] for row in blocks])
    strata=defaultdict(list)
    for i,row in enumerate(population):
        strata[row['domain'],row['opponent_id'],row['candidate_seat']].append(i)
    N=decision['bootstrap_replicates']; point=np.zeros((len(tags),2)); draws=np.zeros((N,len(tags),2))
    rng=np.random.default_rng(decision['bootstrap_seed'])
    for (_,opponent,_),slots in sorted(strata.items()):
        n=len(slots); w=weights[opponent]/(2*n); values=pack[slots].reshape(n,-1)
        point+=w*values.sum(axis=0).reshape(len(tags),2)
        draws+=w*(rng.multinomial(n,[1/n]*n,size=N)@values).reshape(N,len(tags),2)
    out={}
    with np.errstate(divide='ignore',invalid='ignore'):
        for i,tag in enumerate(tags):
            p=point[i,0]/point[i,1]; samples=draws[:,i,0]/draws[:,i,1]; samples=samples[np.isfinite(samples)]
            if np.isfinite(p) and len(samples):
                out[tag]={'mean':float(p),'CI95':np.quantile(samples,[.025,.975]).tolist(),'weight':float(point[i,1])}
    return out


def decide(rows,report,cfg):
    families=defaultdict(set); witnesses=set()
    for row in rows:
        for root in row['roots']:
            if root['class']!='miss' or root.get('factual_entry_prizes',0)<=0:
                continue
            for item in root.get('anchored',{}).get('exact',[]):
                t=item['teacher']
                if t['status']=='matched' and item['old']==0 and t.get('first'):
                    witnesses.add(identity(row)); families[t['first']['factual']].add(identity(row))
    family_weight={name.rsplit('/',1)[1]:v['weight'] for name,v in report.items() if name.startswith('all/family/')}
    best=max(family_weight,key=lambda k:(family_weight[k],k)) if family_weight else None
    coverage=report.get('all/miss/positive_exact_teacher_coverage',{}).get('mean',0.)
    miss=report.get('all/miss/old_misses_exact_teacher_win',{}).get('mean',0.)
    share=family_weight[best]/sum(family_weight.values()) if best else 0.
    recovery=report.get(f'all/family_rescue/{best}',{}).get('CI95',[0.,0.])[0]
    gates={'exact_route_coverage':coverage>=cfg['min_exact_coverage'],
           'ordered_strategy_witness_frequency':miss>=cfg['min_repeatable_teacher_win_rate'],
           'independent_witness_BO3':len(witnesses)>=cfg['min_witness_BO3'],
           'action_family_concentration':share>=cfg['min_family_share'],
           'same_seed_first_action_rescue':recovery>cfg['min_family_rescue_CI_lower']}
    return {'route':'targeted_response' if all(gates.values()) else 'no_admitted_component',
            'gates':gates,'witness_BO3':len(witnesses),'principal_factual_action_family':best,
            'principal_family_share':share,'witness_BO3_by_family':{k:len(v) for k,v in families.items()}}


def matched_controls(rows):
    lookup={(row['domain'],row['source_SHA256'],root['step']):root for row in rows for root in row['roots']}
    pairs=[]
    def own_stat(root):
        exact=[item for item in root.get('anchored',{}).get('exact',[]) if item['teacher']['status']=='matched' and item['old'] is not None]
        return sum(item['old']>0 for item in exact)/len(exact) if exact else None
    for row in rows:
        for root in row['roots']:
            x=own_stat(root)
            for name,control in root.get('matched_controls',{}).items():
                other=lookup[(row['domain'],control['source_SHA256'],control['step'])]; y=own_stat(other)
                if x is not None and y is not None:
                    pairs.append({'domain':row['domain'],'control':name,'miss_SHA256':row['source_SHA256'],
                                  'control_SHA256':control['source_SHA256'],'old_anchor_take_miss':x,'old_anchor_take_control':y})
    return pairs


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); phase=state['forward_phases']['HS4']['retaliation']
        if phase['status']!='development_archived' or verify(phase['analysis_runtime'])!=Path(__file__).resolve():
            raise ValueError('Open only the sealed matched development run')
        protocol=read_json(verify(phase['protocol'])); result=read_json(verify(phase['development_metrics']))
        if result['protocol']!=phase['protocol'] or result['optimizer_steps'] or result['fresh_holdout_opened']:
            raise ValueError('Development route audit scope differs')
        expected=read_json(verify(protocol['development_sources']))['subjects']
        rows=list(map(json.loads,verify(result['source_journal']).read_bytes().splitlines()))
        if [identity(row) for row in rows]!=[identity(row) for row in expected]:
            raise ValueError('Verified audit source list differs')
        for got,want in zip(rows,expected,strict=True):
            if [(r['step'],r['audit_inclusion_probability']) for r in got['roots']]!=[(r['step'],r['audit_inclusion_probability']) for r in want['roots']]:
                raise ValueError('Turn-level sampling weights differ')
        population=read_json(verify(protocol['historical_population']))['data']
        roster=read_json(verify(protocol['source_roster']))
        stats=estimates(population,rows,roster['opponent_weights'],protocol['decision'])
        decision=decide(rows,stats,protocol['decision']); controls=matched_controls(rows)
        target=AUDIT/'DEVELOPMENT_RESULTS.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'population_BO3':len(population),'development_BO3':len(rows),
            'audited_roots':sum(len(r['roots']) for r in rows),'metrics':stats,'matched_controls':controls,'decision':decision,
            'fresh_BO3':0,'formal_BO3':0,'optimizer_steps':0})
        used=state['budget_used']; used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib']+=target.stat().st_size/2**30
        phase['analysis']=ref(target)
        if decision['route']=='no_admitted_component':
            work=ROOT/'runs'/phase['runs']['development']; closure=AUDIT/'RETALIATION_CLOSURE.json'
            names=('REGISTRATION.json','SOURCE_INPUTS.json','remote-job.json','remote-terminal.json','ARTIFACT_DOWNLOAD.json','attempts.json','metrics.json')
            atomic_json(closure,{'at':utcnow(),'status':'closed_no_admitted_component','protocol':phase['protocol'],
                'fixture':phase['fixture'],'development':phase['analysis'],'archive':original_archive(work.name),
                'evidence':{k:ref(work/k) for k in names},'budget_delta':{k:used[k]-v for k,v in phase['baseline_budget_used'].items() if isinstance(v,(float,int))},
                'scientific_updates':0,'fresh_BO3':0,'formal_BO3':0})
            phase.update(status='closed_no_admitted_component',closure=ref(closure)); used['new_workspace_artifacts_gib']+=closure.stat().st_size/2**30
        else:
            phase['status']='targeted_response_admitted'
        state.update(current_phase='HS4_RETALIATION_'+phase['status'].upper(),next_action=decision['route'])
        save(state)
        print(json.dumps({'report':ref(target),**decision}),flush=True)


if __name__=='__main__':
    main()
