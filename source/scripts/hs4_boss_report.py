"""Boss turn estimation with full-BO3 strata and explicit tactical disagreements."""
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
from scripts.hs4_boss_inventory import BOSS_DIR
from scripts.hs4_combo_report import contrast
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle,original_archive

PAIR=(('rule','A'),('predicted','A'),('predicted','rule'),('current_hand','A'),
      ('current_hand','rule'),('current_hand','predicted'))
BANKS=('current_hand','public')


def tactical_change(a,b):
    if a['target']!=b['target']:
        return True
    zero,one=a['windows'][0],b['windows'][0]
    return any(zero.get(key,0)!=one.get(key,0) for key in ('own_knockouts','own_net_prizes','opp_knockouts','opp_net_prizes'))


def blocks(row,n):
    out=defaultdict(lambda:np.zeros(7))
    out['rate/trigger-BO3'][:2]=[bool(row['opportunities']),1.]
    out['rate/trigger-call'][:2]=[row['opportunities'],row['A_calls']]
    for root in row['roots']:
        weight=root['weight']; choices=root['choices']; flags=root['statuses']; seat=row['candidate_seat']
        out['rate/joint-public-selection'][:2]+=weight*np.array([flags['rule']==flags['predicted']=='complete',1.])
        out['rate/current-hand-selection'][:2]+=weight*np.array([flags['current_hand']=='complete',1.])
        for a,b in PAIR:
            name=a+'-'+b
            for bank in BANKS:
                data=root['banks'].get(bank,{})
                terminals={i:[v['terminal_score'] for v in worlds] for i,worlds in data.items()}
                out[bank+'/'+name]+=weight*contrast(choices,terminals,{a:1,b:-1},n)
            primary=root['banks'].get('current_hand',{})
            p,q=str(choices[a]),str(choices[b]); different=p!=q
            if different:
                changed=sum(tactical_change(x,y) for x,y in zip(primary.get(p,[]),primary.get(q,[])))
                timing=sum(x['timing']!=y['timing'] and not tactical_change(x,y)
                           for x,y in zip(primary.get(p,[]),primary.get(q,[])))
            else:
                changed=timing=0
            out['rate/substantive-root/'+name][:2]+=weight*np.array([changed/n,1.])
            out['rate/timing-only-root/'+name][:2]+=weight*np.array([timing/n,1.])
            out['detected/'+name][0]=max(out['detected/'+name][0],bool(changed))
            out['detected/'+name][1]=1.
        real=root['factual']['windows'][1]
        old=root['banks'].get('current_hand',{}).get('0',[])
        if len(old)==n:
            occurrence=np.mean([float(w['windows'][1].get('opp_net_prizes',0)>0) for w in old])
            out['rate/factual-next-turn-counterattack'][:2]+=weight*np.array([real['net_prizes'][1-seat]>0,1.])
            out['rate/simulated-next-turn-counterattack'][:2]+=weight*np.array([occurrence,1.])
            out['rate/counterattack-underprediction'][:2]+=weight*np.array([float(real['net_prizes'][1-seat]>0)-occurrence,1.])
        for arm in ('A','rule','predicted','current_hand'):
            primary=root['banks'].get('current_hand',{}).get(str(choices[arm]),[])
            if len(primary)!=n:
                continue
            out['rate/realized/'+arm][:2]+=weight*np.array([np.mean([v['realized'] for v in primary]),1.])
            for offset,who in ((0,'own'),(1,'opp'),(2,'own')):
                for label in ('knockouts','net_prizes'):
                    values=[r['windows'][offset].get(who+'_'+label,0) for r in primary]
                    out[f'rate/simulated/{arm}/turn{offset}/{label}'][:2]+=weight*np.array([np.mean(values),1.])
    for a,b in PAIR:
        out['detected/'+a+'-'+b][1]=1.
    return out


def estimate(rows,weights,cfg,n):
    tables=[blocks(row,n) for row in rows]
    tags=sorted(set().union(*tables))
    vectors=np.asarray([[row.get(tag,np.zeros(7)) for tag in tags] for row in tables])
    strata=defaultdict(list)
    for i,row in enumerate(rows):
        strata[row['opponent_id'],row['candidate_seat']].append(i)
    replicates=cfg['bootstrap_replicates']; rng=np.random.default_rng(cfg['bootstrap_seed'])
    total=np.zeros((len(tags),7)); draws=np.zeros((replicates,len(tags),7))
    for (opponent,_),indices in sorted(strata.items()):
        size=len(indices); weight=weights[opponent]/(2*size); packed=vectors[indices].reshape(size,-1)
        total+=weight*packed.sum(axis=0).reshape(len(tags),7)
        draws+=weight*(rng.multinomial(size,[1/size]*size,size=replicates)@packed).reshape(replicates,len(tags),7)
    report={}
    with np.errstate(divide='ignore',invalid='ignore'):
        for i,tag in enumerate(tags):
            p,s=total[i],draws[:,i].T
            def ratio(a,b):
                point=p[a]/p[b]; samples=s[a]/s[b]; samples=samples[np.isfinite(samples)]
                return {'mean':float(point),'CI95':np.quantile(samples,[.025,.975]).tolist()} if np.isfinite(point) and len(samples) else None
            if tag.startswith(('rate/','detected/')):
                report[tag]=ratio(0,1)
            else:
                low,hi=ratio(0,4),ratio(1,4)
                report[tag]={'effect_complete':ratio(2,3),'joint_CI95':[low['CI95'][0],hi['CI95'][1]],
                    'coverage_on_different':ratio(5,6),'plan_disagreement_rate':ratio(6,4)}
    return report


def observations(rows,weights):
    """All factual turns, not only the two selected simulation prompts per BO3."""
    strata=Counter((r['opponent_id'],r['candidate_seat']) for r in rows)
    counts=Counter(); total=defaultdict(Counter); amounts=Counter(); plays=[]
    for r in rows:
        seat=r['candidate_seat']; st=(r['opponent_id'],seat); w=weights[st[0]]/(2*strata[st])
        for root in r['roots']:
            route=root['route']; counts[route]+=1; amounts[route]+=w
            if root['target']:
                plays.append(root['target']['id'])
            for offset,who in ((0,seat),(1,1-seat),(2,seat)):
                for name in ('knockouts','prize_draws','net_prizes'):
                    total[route][f'turn{offset}/{name}']+=w*root['windows'][offset][name][who]
    return {'route_turn_counts':dict(counts),'distinct_observed_target_ids':len(set(plays)),
            'per_turn_by_factual_route':{r:{k:float(v/amounts[r]) for k,v in totals.items()} for r,totals in total.items()}}


def decide(rows,estimates,cfg):
    dissent={}
    for a,b in PAIR:
        dissent[a+'-'+b]=sum(any(tactical_change(x,y) for root in row['roots'] if root['choices'][a]!=root['choices'][b]
            for x,y in zip(root['banks'].get('current_hand',{}).get(str(root['choices'][a]),[]),
                           root['banks'].get('current_hand',{}).get(str(root['choices'][b]),[]))) for row in rows)
    public=estimates.get('rate/joint-public-selection')
    oracle=estimates.get('rate/current-hand-selection')

    def passes(name,point):
        values=estimates.get('current_hand/'+name,{})
        gain,covered=values.get('effect_complete'),values.get('coverage_on_different')
        return bool(gain and covered and gain['mean']>=point and values['joint_CI95'][0]>0
                    and covered['mean']>=cfg['minimum_terminal_coverage'] and dissent[name]>=cfg['minimum_substantive_BO3'])

    viable=public and public['mean']>=cfg['minimum_selection_coverage']
    rule=bool(viable and passes('rule-A',cfg['minimum_gain_vs_A']))
    predicted=bool(viable and passes('predicted-A',cfg['minimum_gain_vs_A']) and passes('predicted-rule',0.))
    latent=bool(oracle and oracle['mean']>=cfg['minimum_selection_coverage'] and passes('current_hand-A',cfg['minimum_gain_vs_A'])
                and passes('current_hand-rule',cfg['minimum_oracle_gain_vs_rule']))
    return {'route':'predicted_validation' if predicted else 'rule_validation' if rule else 'localize_component' if latent else 'no_promising_signal',
            'rule_vs_A_passed':rule,'predicted_increment_passed':predicted,'oracle_increment_passed':latent,
            'substantive_disagreement_source_BO3_lower_bound':dissent}


def main():
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state)
        phase=state['forward_phases']['HS4']['boss']
        if phase['status']!='development_archived' or verify(phase['analysis_runtime'])!=Path(__file__).resolve():
            raise ValueError('Only the sealed complete development study can be analyzed here')
        cfg=read_json(verify(phase['protocol'])); n=cfg['simulation']['worlds']
        metric=read_json(verify(phase['development_metrics']))
        if metric['protocol']!=phase['protocol'] or metric['formal_BO3'] or metric['optimizer_steps']:
            raise ValueError('Development worker used unexpected protocol or scientific training')
        parsed=lambda path:list(map(json.loads,verify(path).read_bytes().splitlines()))
        rows=parsed(metric['source_journal']); factual=parsed(cfg['factual_journal']); expected={r['series_id']:r for r in factual}
        if len(rows)!=len(factual) or len(rows)!=192 or len({r['source_SHA256'] for r in rows})!=192 or len({r['public_trajectory_SHA256'] for r in rows})!=192:
            raise ValueError('Full, distinct development BO3s are required before viewing results')
        for row in rows:
            source=expected[row['series_id']]
            if row['source_SHA256']!=source['source_SHA256'] or row['public_trajectory_SHA256']!=source['public_trajectory_SHA256']:
                raise ValueError('A paired source differs from the frozen replay')
            if len(row['roots'])!=min(row['opportunities'],cfg['simulation']['max_roots_per_BO3']) or abs(sum(r['weight'] for r in row['roots'])-row['opportunities'])>1e-8:
                raise ValueError('Turn opportunity weights or inner sampled roots differ')
        weights=read_json(verify(cfg['source_roster']))['opponent_weights']
        stats=estimate(rows,weights,cfg['analysis'],n)
        decision=decide(rows,stats,cfg['analysis'])
        target=BOSS_DIR/'DEVELOPMENT_RESULTS.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'development_BO3':len(rows),
            'sampled_turns':sum(len(r['roots']) for r in rows),'factual_observations':observations(factual,weights),
            'estimate':stats,'decision':decision,'newly_trained_steps':0,'fresh_holdout_opened':0,'formal_BO3':0})
        phase.update(status='closed_development_negative' if decision['route']=='no_promising_signal' else decision['route']+'_admitted',analysis=ref(target))
        used=state['budget_used']
        used['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        used['new_workspace_artifacts_gib']+=target.stat().st_size/2**30
        if decision['route']=='no_promising_signal':
            run=ROOT/'runs'/phase['runs']['development']
            closure=BOSS_DIR/'BOSS_CLOSURE.json'
            files=('remote-job.json','remote-terminal.json','ARTIFACT_DOWNLOAD.json','attempts.json','REGISTRATION.json','SOURCE_INPUTS.json')
            atomic_json(closure,{'at':utcnow(),'status':phase['status'],'protocol':phase['protocol'],
                'inventory':phase['inventory'],'fixture':phase['fixture'],'development':phase['analysis'],
                'remote_archive':original_archive(run.name),'run_evidence':{name:ref(run/name) for name in files},
                'budget_delta':{k:used[k]-v for k,v in phase['baseline_budget_used'].items() if isinstance(v,(float,int))},
                'newly_trained_steps':0,'fresh_holdout_BO3':0,'formal_BO3':0})
            phase['closure']=ref(closure); used['new_workspace_artifacts_gib']+=closure.stat().st_size/2**30
        state.update(current_phase='HS4_BOSS_'+phase['status'].upper(),next_action=decision['route'])
        save(state)
        print(json.dumps({'result':ref(target),**decision}),flush=True)


if __name__=='__main__':
    main()
