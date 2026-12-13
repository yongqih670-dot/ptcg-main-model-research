"""Complete historical public-panel coverage and independent transition audit."""
import collections,copy,gzip,json,unittest
import numpy as np
from .control import ROOT,read,sha,atomic
from .features import Consequences,FIELDS
from ptcg_lab.public_cg.api import all_card_data,all_attack


def audit(run,guard):
    suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    with (run/'tests.txt').open('w',encoding='utf-8') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    if not result.wasSuccessful():raise ValueError('CPU differential correctness tests failed')
    f=Consequences({c.cardId:c for c in all_card_data()},{a.attackId:a for a in all_attack()})
    old=ROOT.parent;counts=collections.defaultdict(collections.Counter);fields=collections.defaultdict(collections.Counter)
    witnesses=collections.Counter();mismatches=[];inputs=[];hidden=0;partial=0;wild=0;games=0
    for previous in sorted((old/'runs').iterdir()):
        if not (previous/'config.json').exists():continue
        cfg=read(previous/'config.json')
        if cfg['mode']!='evaluate' or cfg.get('engineering_only'):continue
        for outcome in read(previous/'outcomes.json'):
            guard();games+=1;assignment=outcome['assignment'];key=f"{assignment['opponent']}/seat{assignment['seat']}"
            path=old/outcome['public_trace_path']
            if sha(path)!=outcome['public_trace_sha256']:raise ValueError('Historical public trace changed')
            inputs.append(dict(path=str(path),sha256=outcome['public_trace_sha256']))
            with gzip.open(path,'rt',encoding='utf-8') as stream:trace=json.load(stream)
            for ti,entry in enumerate(trace):
                guard();o=entry['observation'];options=o['select']['option'];cur=o['current'];seat=cur['yourIndex'];me=cur['players'][seat]
                extra,reasons=f.make(o,[],'M2')
                for option,x,reason in zip(options,extra,reasons):
                    if option.get('type')!=8:continue
                    counts[key]['manual_candidates']+=1
                    if not x[0]:continue
                    counts[key]['recognized']+=1
                    if reason=='supported':counts[key]['core_after_supported']+=1
                    else:partial+=1
                    for i,name in enumerate(FIELDS):fields[key][name]+=int(x[32+i])
                    if x[61] or x[62]:raise ValueError('Full legality incorrectly claimed known')
                if any(x[0] for x in extra) and hidden<240:
                    dirty=copy.deepcopy(o);dirty['oracle']={'secret':123};dirty['future_rewards']=[1]
                    dirty['current']['players'][1-seat]['hand']=[{'id':999999}]
                    other,_=f.make(dirty,[],'M2')
                    if not np.array_equal(extra,other):raise ValueError('Hidden truth affects extra features')
                    hidden+=1
                # An actual chosen single basic manual attachment is followed
                # by the actor's next public decision. Assert only same-round,
                # same-turn target identity; record all uncheckable reasons.
                if len(entry['action'])!=1 or ti+1==len(trace):continue
                index=entry['action'][0]
                if not 0<=index<len(options) or not extra[index,0] or not extra[index,60]:continue
                op=options[index];pk=me['active' if op['inPlayArea']==4 else 'bench'][op['inPlayIndex']]
                nxt=trace[ti+1]['observation']['current']
                if any(cur.get(k)!=nxt.get(k) for k in ('round','turn')):
                    counts[key]['transition_round_or_turn_changed']+=1;continue
                next_me=nxt['players'][seat]
                target=next((p for p in next_me['active']+next_me['bench'] if p and p['serial']==pk['serial']),None)
                if target is None:
                    counts[key]['transition_target_missing']+=1;continue
                et=int(f.cards[me['hand'][op['index']]['id']].energyType)
                expected=collections.Counter(pk['energies']+[et]*int(extra[index,28]*2))
                if collections.Counter(target['energies'])!=expected:
                    mismatches.append(dict(trace=str(path),entry=ti,expected=dict(expected),observed=target['energies']))
                witnesses[assignment['opponent']]+=1
                if extra[index,28]==1:wild+=1
    gates=read(ROOT/'ENGINEERING_PLAN.json')['coverage_gates']
    passed=games==288 and not mismatches and hidden>=48
    for key,row in counts.items():
        row['core_after_fraction']=row['core_after_supported']/max(1,row['manual_candidates'])
        passed &= row['manual_candidates']>=gates['each_development_opponent_seat_min_candidates'] and row['core_after_fraction']>=gates['each_development_opponent_seat_core_after_fraction']
    passed &= len(counts)==6 and all(witnesses[o]>=20 for o in ('lucario','alakazam','archaludon'))
    result=dict(passed=bool(passed),tests_run=result.testsRun,complete_historical_BO3=games,coverage=dict(counts),known_field_counts=dict(fields),
        actual_transition_witnesses=dict(witnesses),wild_growth_transition_witnesses=wild,transition_mismatches=mismatches,
        hidden_truth_cases=hidden,partial_candidates=partial,inputs=inputs,source_sha256=sha(ROOT/'source/lm/features.py'),
        limitation='Historical development public views reused for mechanism validation; no new outcome or holdout inference.')
    atomic(run/'metrics.json',result);atomic(ROOT/'reports/FEATURE_AUDIT.json',result)
    if not passed:raise ValueError('Predeclared fieldwise coverage/transition gate failed')
