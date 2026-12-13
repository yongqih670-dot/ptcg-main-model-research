"""Whole-source contrasts for promotion, other response, and the next own turn."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs4_attack_follow import GUARDS
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_control import FOLLOW,load,publish
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK

TERMINAL=('rule_rule','old_rule','rule_old','old_old','rule_rule_A','old_old_A')
JUDGES=('rule_rule_A','old_old_A')


def read_rows(binding):
    return [json.loads(line) for line in verify(binding).read_bytes().splitlines()]


def first_difference(old,rule):
    for a,b in zip(old['early_opponent_choices'],rule['early_opponent_choices']):
        if a['input']!=b['input']:
            return {'kind':'no_identical_input'}
        if a['chosen']!=b['chosen']:
            return {'kind':'promotion' if a['promotion'] else 'other_old_vs_rule',
                'turn_offset':a['offset'],'context':a['context'],'old_family':a['old_family'],
                'rule_family':a['rule_family'],'old_target':a['old_target'],'rule_target':a['rule_target'],
                'public_input_sha256':a['input']}
    return {'kind':'no_action_difference'}


def terminal_delta(grid):
    old,attack=(grid[k]['terminal_score'] for k in ('A','attack'))
    return None if old is None or attack is None else attack-old


def conservative_limits(grid):
    a,b=(grid[k]['terminal_score'] for k in ('A','attack'))
    return ((b if b is not None else 0)-(a if a is not None else 1),
            (b if b is not None else 1)-(a if a is not None else 0))


def prize_delta(grid):
    a,b=(grid[k]['prize_windows'] for k in ('A','attack'))
    return [b[i].get(k,0)-a[i].get(k,0) for i,k in ((0,'A'),(1,'opponent'),(2,'A'))]


def attack_ready(path,offset):
    entry=path['main_entry'].get(str(offset))
    return None if entry is None else bool(entry['attack_menu'])


def own_attack(path,offset):
    return any(path['attack_ids'][offset])


def group_weights(census,roster):
    counts=defaultdict(Counter)
    for row in census:
        counts[row['opponent_id'],row['candidate_seat']].update(source=1,trigger=int(bool(row['opportunities'])))
    return {key:roster['opponent_weights'][key[0]]/2*row['trigger']/row['source'] for key,row in counts.items()}


def paired_boot(rows,weights,metrics,policy,*,ci=True):
    cohorts=defaultdict(list)
    for row,values in rows:
        if values:
            v=np.zeros((len(metrics),2))
            for label,values_per_world in values.items():
                valid=[x for x in values_per_world if x is not None]
                if valid:
                    pos=metrics.index(label)
                    v[pos]=[sum(valid)/len(valid),1]
            cohorts[row['opponent_id'],row['candidate_seat']].append(v)
    tot=np.zeros((len(metrics),2)); boot=np.zeros((policy['bootstrap'],len(metrics),2)) if ci else None
    rng=np.random.default_rng(policy['seed'])
    for cell,records in sorted(cohorts.items()):
        n=len(records); x=np.array(records); w=weights[cell]/n
        tot+=w*x.sum(axis=0)
        if ci:
            indices=rng.multinomial(n,[1/n]*n,size=len(boot))
            boot+=w*(research@example.invalid(n,-1)).reshape(boot.shape)
    output={}
    for i,label in enumerate(metrics):
        point=float(tot[i,0]/tot[i,1]) if tot[i,1] else None
        interval=None
        if ci and point is not None:
            selected=boot[:,i][boot[:,i,1]>0]
            interval=np.quantile(selected[:,0]/selected[:,1],[.025,.975]).tolist() if len(selected) else None
        output[label]={'point':point,'CI95':interval}
    return output


def structural_contrasts(rows,weights,analysis):
    callbacks=['terminal/'+x for x in TERMINAL]+['promotion_factor','response_factor','promotion_response_interaction',
        'own_next_A_effect_after_rule','own_next_A_effect_after_old','diagonal_discrepancy']
    measures=[]; keys=('A/current_prize','opponent/next_prize','A/following_prize','A/cumulative_prize_race',
                      'opponent/legal_attack_at_entry','opponent/attack_executed','A/legal_attack_at_entry','A/attack_executed')
    traces=[]; tactical=defaultdict(list); cases=[]
    divergences=defaultdict(Counter); unique=defaultdict(Counter); outcomes=Counter(); promotions=defaultdict(Counter)
    for row in rows:
        vals=defaultdict(list); each={key:defaultdict(list) for key in TERMINAL}; saw=set()
        for world in row['traces']:
            outcomes[world['status']]+=1
            if world['status']!='complete':
                continue
            grid=world['arms']; ds={arm:terminal_delta(group) for arm,group in grid.items()}
            for arm,group in grid.items():
                vals['terminal/'+arm].append(ds[arm])
                early,ret,after=prize_delta(group)
                for var,n in zip(keys[:4],(early,ret,after,early-ret+after),strict=True):
                    each[arm][var].append(n)
                for offset,player in ((1,'opponent'),(2,'A')):
                    ctl,alt=(attack_ready(group[k],offset) for k in ('A','attack'))
                    if ctl is not None and alt is not None:
                        each[arm][player+'/legal_attack_at_entry'].append(int(alt)-int(ctl))
                    each[arm][player+'/attack_executed'].append(int(own_attack(group['attack'],offset))-int(own_attack(group['A'],offset)))
            rr,pr,rp,pp=(ds[k] for k in TERMINAL[:4])
            if None not in (rr,pr,rp,pp):
                vals['promotion_factor'].append(((pr-rr)+(pp-rp))/2)
                vals['response_factor'].append(((rp-rr)+(pp-pr))/2)
                vals['promotion_response_interaction'].append(pp-pr-rp+rr)
                vals['diagonal_discrepancy'].append(pp-rr)
            for prefix,old_name in (('rule','rule_rule'),('old','old_old')):
                d0,d1=(ds[key] for key in (old_name,old_name+'_A'))
                if None not in (d0,d1):
                    vals[f'own_next_A_effect_after_{prefix}'].append(d1-d0)
            for role in ('A','attack'):
                old,rule=(grid[contrast][role] for contrast in ('old_old','rule_rule'))
                first=first_difference(old,rule); label=first['kind']
                divergences[role][label]+=1; saw.add((role,label))
                a,b=(q['promotions'][0]['target'] if q['promotions'] else None for q in (old,rule))
                promotions[role]['different_forced_targets']+=a is not None and b is not None and a!=b
                promotions[role]['both_have_forced_target']+=a is not None and b is not None
                if label not in ('no_action_difference','no_identical_input') and len(cases)<500:
                    cases.append({'source':row['source_SHA256'],'opponent':row['opponent_id'],'seat':row['candidate_seat'],
                        'world':world['world'],'root_action':role,'first_difference':first,'terminal_deltas':ds})
        for role,label in saw:
            unique[role][label]+=1
        measures.append((row,vals))
        for arm in TERMINAL:
            tactical[arm].append((row,each[arm]))
    return {'original_parity_by_world':dict(outcomes),'worlds_scheduled':len(rows)*8,
        'terminal_contrasts':paired_boot(measures,weights,callbacks,analysis),
        'tactical_deltas':{arm:paired_boot(tactical[arm],weights,list(keys),analysis,ci=False) for arm in TERMINAL},
        'first_same_input_action_difference_world_counts':{k:dict(v) for k,v in divergences.items()},
        'first_same_input_action_difference_source_counts':{k:dict(v) for k,v in unique.items()},
        'first_forced_promotion_target':{k:dict(v) for k,v in promotions.items()},'examples':cases}


def guard_summary(rows,weights,plan):
    settings=plan['analysis']; result={}
    for guard in GUARDS:
        by_cell=Counter(); by_seat=Counter(); by_opp=Counter(); data=[]; standalone=[]
        for row in rows:
            attack=bool(row['public_conditions'] and row['public_conditions']['attack_if'][guard])
            if attack:
                by_seat[row['candidate_seat']]+=1; by_opp[row['opponent_id']]+=1; by_cell[row['opponent_id'],row['candidate_seat']]+=1
            v=defaultdict(list)
            for world in row['traces']:
                if world['status']!='complete' and attack:
                    continue
                for judge in JUDGES:
                    v[judge].append(terminal_delta(world['arms'][judge]) if attack else 0.)
                    if attack:
                        lo,hi=conservative_limits(world['arms'][judge]); v['lo'].append(lo); v['hi'].append(hi)
                    else:
                        v['lo'].append(0.);v['hi'].append(0.)
                    v['combined'].append(v[judge][-1])
            data.append((row,v))
            if attack:
                standalone.append((row,v))
        specs=['combined','lo','hi',*JUDGES]
        overall=paired_boot(data,weights,specs,settings); selected=paired_boot(standalone,weights,specs,settings)
        support=sum(by_seat.values()); point=selected['combined']['point']
        coverage=len([row for row,_ in standalone if len([w for w in row['traces'] if w['status']=='complete'])>=7])
        enough=(support>=settings['minimum_unique_changed_sources'] and len(by_opp)>=settings['minimum_opponents']
                and min(by_seat[0],by_seat[1])>=settings['minimum_each_seat'] and coverage>=.8*support)
        passed=bool(enough and point is not None and point>=settings['validation_gain_threshold']
                    and all(selected[j]['point'] is not None and selected[j]['point']>0 for j in JUDGES))
        result[guard]={'unique_changed_sources':support,'by_opponent':dict(by_opp),'by_seat':dict(by_seat),
            'selected':selected,'all_trigger_opportunities':overall,'source_support_passes':enough,'development_admissible':passed}
    comparisons=[k for k,v in result.items() if v['development_admissible']]
    selected=max(comparisons,key=lambda key:min(result[key]['selected'][judge]['point'] for judge in JUDGES),default=None)
    return result,selected


def main():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='routes_archived':
            raise ValueError('Expected unopened and sealed route output')
        protocol=read_json(verify(phase['protocol'])); receipt=read_json(verify(phase['routes'])); roster=read_json(verify(protocol['source_roster']))
        rows=read_rows(receipt['journal']); fixed=read_json(verify(protocol['panel']))['subjects']
        if len(rows)!=68 or [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in fixed] or receipt['new_holdout_reads']:
            raise ValueError('Whole-source route proof differs')
        w=group_weights(read_rows(protocol['previous_census']),roster)
        result=structural_contrasts(rows,w,protocol['analysis']); guards,candidate=guard_summary(rows,w,protocol)
        parity=result['original_parity_by_world'].get('complete',0)/result['worlds_scheduled']
        if parity<.95:
            candidate=None
        target=FOLLOW/'DEVELOPMENT_CONTRASTS.json'; examples=FOLLOW/'SAME_INPUT_DIVERGENCES.json'
        atomic_json(examples,{'at':utcnow(),'routes':phase['routes'],'witnesses':result.pop('examples')})
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'routes':phase['routes'],'examples':ref(examples),
            **result,'original_parity_fraction':parity,'public_conditions':guards,'one_public_condition_selected':candidate,
            'fallback_fresh_confirmation':'Preregister the promotion-risk contrast and the avoid-ready-promotion public condition descriptively if no candidate was admitted.'})
        phase.update(status='development_archived',development=ref(target))
        publish(state,'DEVELOPMENT_ARCHIVED','Freeze independent whole BO3 confirmation before generation',started,[target,examples])
        print(json.dumps({'development':ref(target),'original_parity':parity,'candidate':candidate,'terminal':result['terminal_contrasts']}),flush=True)


if __name__=='__main__':
    main()
