"""Summarize repeated legal tactical misses at the complete-source level."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_report import conditional_weights
from scripts.hs4_attack_follow_report import paired_boot,read_rows
from scripts.hs4_register import ref,verify
from scripts.hs4_residual_prize_control import STUDY,load,publish
from scripts.hs4_value_control import LOCK

JUDGES=('old','rule')
SOURCES=('unanimous_miss','other_factual_positive','factual_negative')


def literal(action):
    kinds=[]
    for step in action['action']:
        key=next((f'{name}={step[name]}' for name in ('played','attack','target','resource') if step.get(name) is not None),'')
        if key:
            kinds.append(key)
    return '+'.join(kinds) or 'unspecified'


def report(rows,census,roster,bootstrap):
    by_scope={stratum:[] for stratum in ('complete',*SOURCES)}; parity=Counter(); coverage=defaultdict(set)
    mismatches=defaultdict(Counter); exact_trials=Counter(); route_support={}; free_outcomes=defaultdict(Counter)
    literal_misses=defaultdict(Counter); literal_repairs=defaultdict(Counter)
    families=Counter()

    def route(case):
        if case not in route_support:
            route_support[case]={x:defaultdict(set) for x in ('tested','rescued','regressed','opponents','seats')}
        return route_support[case]

    for row in rows:
        stratum=row['class']; source=row['source_SHA256']; actor=1-row['candidate_seat']; parity.update(row['previous_public_parity'])
        exact=set(); observed=Counter(s['family'] for s in row['factual'] if s['side']==actor); measures=defaultdict(list)
        for name in observed:
            families[(stratum,name)]+=1
        measures['factual/prize']=[int(row['factual_prizes']>0)]
        for judge in JUDGES:
            measures[f'public/{judge}']=[int(v['prizes']>0) for v in row['public'][judge] if v['status']=='complete']
        for t in row['teacher']:
            exact_trials[(stratum,'complete' if t['complete_replay'] else 'diverged')]+=1
            if t['failure']:
                info=t['failure']; chance=info['stochastic_prefix']
                mismatches[stratum][('coin' if 'Coin' in chance else 'shuffle' if 'Shuffle' in chance else
                    'draw_only' if 'Draw' in chance else 'before_randomness',info['reason'],info['step'])]+=1
            for j,p in t['free_prizes'].items():
                if p is not None:
                    measures[f'exact/{j}'].append(int(p>0))
                    if t['complete_replay']:
                        free_outcomes[stratum][(j,bool(p))]+=1
            if not t['complete_replay']:
                continue
            coverage[stratum].add(source)
            for j,item in t['choices'].items():
                if t['free_prizes'][j] not in (0,None):
                    continue
                facts=item['factual']; alternative=item['response']
                literal_misses[(stratum,j)][(facts['family'],literal(facts),alternative['family'])]+=1
            for name,judges in t['one_step_tests'].items():
                for j,case in judges.items():
                    tested=case['compared_action_only']
                    if any(x is None for x in tested):
                        continue
                    a,b=map(bool,tested); good=b>a; bad=b<a
                    exact.add(name); route(name)['tested'][stratum].add(source)
                    measures[f'prefix_intervention/{name}/{j}'].append(int(b)-int(a))
                    if good:
                        key=literal(case['factual'])
                        literal_repairs[(stratum,j)][(name,key,case['response']['family'])]+=1
                        route(name)['rescued'][stratum].add(source)
                        route(name)['opponents'][stratum].add(row['opponent_id'])
                        route(name)['seats'][stratum].add(row['candidate_seat'])
                    if bad:
                        route(name)['regressed'][stratum].add(source)
        if exact:
            for name in exact:
                measures[f'prefix_test_available/{name}']=[1]
        for key in ('complete',stratum):
            by_scope[key].append((row,measures))
    estimates={}
    for key,records in by_scope.items():
        metrics=sorted({name for _,m in records for name in m if m[name]})
        estimates[key]={'whole_BO3':len(records),'scores':paired_boot(
            records,conditional_weights(census,[r for r,_ in records],roster),metrics,bootstrap)}
    def format_cases(cases):
        return {scope+'/'+judge:[{'family':f,'literal':l,'alternative':a,'worlds':n}
                     for (f,l,a),n in table.most_common(50)] for (scope,judge),table in cases.items()}
    candidates=[]
    for name,data in route_support.items():
        ranks={'family':name}
        for k,source_class in data.items():
            ranks[k]={key:sorted(value) if k in ('opponents','seats') else len(value) for key,value in source_class.items()}
        candidates.append(ranks)
    candidates.sort(key=lambda x:(sum(x['rescued'].values()),x['rescued'].get('unanimous_miss',0),x['family']),reverse=True)
    return {'scope_estimates':estimates,'public_reproduction':dict(parity),'fully_replayed_BO3':{k:len(v) for k,v in coverage.items()},
        'factual_action_scope_frequency':{c:{f:n for (scope,f),n in families.items() if c==scope} for c in SOURCES},
        'verified_prefix_families_ranked':candidates,'first_choice_miss_literals':format_cases(literal_misses),
        'verified_rescue_literals':format_cases(literal_repairs),
        'exact_trial_totals':[{ 'scope':scope,'status':status,'worlds':n} for (scope,status),n in exact_trials.items()],
        'exact_same_world_prize_scopes':{c:[{'judge':j,'hit':k,'worlds':n} for (j,k),n in x.items()] for c,x in free_outcomes.items()},
        'replay_mismatches':{k:[{'chance_before':chance,'reason':reason,'step':i,'worlds':n}
            for (chance,reason,i),n in x.most_common()] for k,x in mismatches.items()}}


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='audit_archived':
            raise ValueError('A complete native legal route audit is required')
        cfg=read_json(verify(p['protocol'])); prev=read_json(verify(cfg['prior_independent_protocol']))
        cont=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
        index=read_json(verify(cfg['development_inventory'])); m=read_json(verify(p['audit'])); rows=read_rows(m['journal'])
        census=[r for x in index['blocks'] for r in read_rows(x['old_census'])]
        if len(census)!=3072 or len(rows)!=181 or [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in index['subjects']]:
            raise ValueError('Audit source scope differs')
        result=report(rows,census,roster,prev['bootstrap'])
        if result['public_reproduction']!={'equal':2896}:
            raise ValueError(f'Prior baseline did not reproduce: {result["public_reproduction"]}')
        path=STUDY/'LEGAL_ROUTE_EVIDENCE.json'
        atomic_json(path,{'at':utcnow(),'protocol':p['protocol'],'native_audit':p['audit'],'analysis_runtime':ref(Path(__file__)),
            **result,'comparison_scope':'Whole-source stratified intervals; prefix intervention uses fully verified native teacher path '
               'and changes exactly the tested action from the same factual prefix. The parent continues autonomously. '
               'Counts by family may overlap. Exact private cards and ordered draws exist only in the diagnostic.',
            'fresh_independent_BO3':0})
        p.update(status='legal_evidence_ready',legal_evidence=ref(path))
        publish(s,p['status'],'Select at most one observed mechanism based on legal and same-world evidence',began,(path,))
        print(json.dumps({'evidence':p['legal_evidence'],'replayed':result['fully_replayed_BO3'],
            'ranked':result['verified_prefix_families_ranked'][:5]}),flush=True)


if __name__=='__main__':
    main()
