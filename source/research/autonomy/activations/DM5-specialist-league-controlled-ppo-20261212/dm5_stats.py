"""The predeclared DM5 BO3 strata. All comparisons use independent arm draws."""
from dm5_eval import *
BASE,AA,BB=ARMS
PAIRS={'A-DM4':(AA,BASE),'B-DM4':(BB,BASE),'B-A':(BB,AA)}
MOLE=['5f11d3b72fed','b450c2ddc428']
PURE=['43e36f74babd','888f4a92d894','ddb0c0c25290']
BLAZE=['6237e143a5c3','9fc23c2b3b1b']
GRASS='3a66bfdc8a48'
def weights(plan):
    meta=DM1/'TOP100_META_AND_DECKS.json'
    bands=load(meta)['rank_bands'];roster=load(E/'FROZEN_EXACT_DECK_ROSTER.json')['decks_by_prefix']
    output={}
    for k in ('Top-30','Top-10'):
        band=bands[k];dist={x['archetype']:x for x in band['distribution']}
        variant={x['variant']:x['appearances'] for x in dist[roster['43e36f74babd']['archetype']]['variants']}
        pure=variant['多龙巴鲁托 ex']
        counts={key:dist.get(roster[key]['archetype'],{}).get('appearances',0) for key in plan['A_counts']}
        counts.update({'43e36f74babd':pure/2,'888f4a92d894':pure/2,'6237e143a5c3':variant['火焰鸡 ex 混合']})
        if k=='Top-30':check(counts==plan['A_counts'] and band['sample']['appearances']==plan['A_total_Top30_appearances'],'prior weighting changed')
        output[k]=dict(counts=counts,covered=sum(counts.values()),total=band['sample']['appearances'],source=ref(meta),
             frozen_at='2026-11-16',normalized_over_represented_slots=True,exploratory=k=='Top-10')
    return output
def summarize(rows,draws):
    return {**counts(rows),'strict_CI':ci(draws[0]),'score_CI':ci(draws[1])}
def metric(scores,wins,reps):
    arms={name:dict(score=scores[name],score_CI=ci(reps[name][1]),strict=wins[name],strict_CI=ci(reps[name][0])) for name in scores}
    differences={}
    for label,(x,y) in PAIRS.items():
        if not {x,y}<=set(arms):continue
        samples=100*(reps[x]-reps[y])
        differences[label]=dict(pp=100*(scores[x]-scores[y]),CI95_pp=ci(samples[1]),
            strict_pp=100*(wins[x]-wins[y]),strict_CI95_pp=ci(samples[0]),
            exploratory_Bonferroni3_CI_pp=np.quantile(samples[1],[.025/3,1-.025/3]).tolist())
    return dict(arms=arms,differences=differences)
def combine(terms):
    scores={};wins={};samples={}
    names=set(terms[0][1]['arms'])
    for name in sorted(names):
        scores[name]=sum(w*v['arms'][name]['score'] for w,v,b in terms)
        wins[name]=sum(w*v['arms'][name]['strict'] for w,v,b in terms)
        samples[name]=sum(w*b[name] for w,v,b in terms)
    return metric(scores,wins,samples),samples
def aggregate(cells,draws,keys,weights=None):
    keys=list(keys)
    w=np.array([weights[k] for k in keys],dtype=float) if weights else np.array([len(cells[k]) for k in keys],dtype=float)
    v,samples=combine([(float(n/sum(w)),dict(arms={k[0]:counts(cells[k])}),{k[0]:draws[k]}) for k,n in zip(keys,w)])
    return v,samples
def mean_arms(cells,draws,where,weights=None):
    results={};rep={};scores={};wins={}
    for arm in ARMS:
        keys=[k for k in cells if k[0]==arm and where(*k[1:])]
        w=np.array([weights[k[2]] if weights is not None else len(cells[k]) for k in keys],dtype=float)
        check(len(w)>0 and w.sum()>0,'empty stratum')
        w/=w.sum()
        scores[arm]=sum(float(a)*counts(cells[k])['score'] for a,k in zip(w,keys))
        wins[arm]=sum(float(a)*counts(cells[k])['strict'] for a,k in zip(w,keys))
        rep[arm]=sum(float(a)*draws[k] for a,k in zip(w,keys))
        results[arm]=counts([r for k in keys for r in cells[k]])
    res=metric(scores,wins,rep)
    res['unweighted_counts']=results
    return res,rep
def overlaps(h):
    panel=load(verify(h['original_AB']));C=load(verify(h['frozen_C']))['opponents']
    panel['C']={row['id']:row for row in C}
    teachers={x['winner_deck'] for group in load(verify(h['cohort']))['groups'].values() for x in group}
    out={}
    for k in ('A','B'):
        league=load(verify(h['leagues'][k]))
        fixed=league['fixed_opponents'];models={x['model_sha256'] for x in fixed}
        snapshots=load(M/('PPO_RESULT_'+k+'.json'))['history_models']
        models.update(x['sha256'] for x in snapshots)
        decks={x['exact_deck_sha256'] for x in fixed}|{D1}
        cold=load(ROOT/'runs'/h['finished'][k]['run']/'remote-results/DM5_FINAL_COLD.json')
        sem={x['semantic'] for x in cold['history']}|set(league['semantic_identities'].values())
        out[k]={}
        for panel_id,catalog in panel.items():
            rows={}
            for name,spec in catalog.items():
                d=spec['exact_deck_sha256'];f=spec.get('model_sha256')
                rows[name]=dict(same_own_BC_teacher=d in teachers,same_PPO_deck=d in decks,same_PPO_model=bool(f and f in models),
                    exact_policy_slots=[v['id'] for v in fixed if v['exact_deck_sha256']==d and v['model_sha256']==f])
                if panel_id=='C':check(f not in models and spec['identity'] not in sem,'C independence violation')
                if panel_id=='B':check(d not in decks|teachers,'B deck overlap')
            out[k][panel_id]=rows
    return dict(arms=out,C_independent_of_current_policy_identities=True,B_history='DM3 and DM4 development panel; not a new or fully independent policy test.',
            identities_limit='Deck, ancestry, training games and implementation can overlap. Panel C excludes actual training opponent policy identities.',
            B_no_own_BC_or_PPO_deck=True,teacher_decks=sorted(teachers))
def compute(h):
    rng=np.random.default_rng(2026121255);plan=load(verify(h['schedule']))
    meta=weights(plan);cells=defaultdict(list);samples={};evidence={};summary={};distributions={};panels={}
    for label,n in zip('ABCDE',(2400,1800,3600,2000,1000)):
        rows=load(verify(h['indices'][label]));check([x['task'] for x in rows]==plan[label] and len(rows)==n,'frozen assignments')
        for row in rows:
            item=row['task'];k=(item['arm'],label,item['opponent_prefix'],item['seat'])
            record=load(verify(row['series']));verify(row['replay'])
            check(record['statuses']==['DONE','DONE'] and not any(record[key] for key in ['error','policy_invalid_count','internal_random_fallback_count']) and record['result']==row['outcome'] and record['series_id']==item['id'] and len(record['games']) in (2,3),'protocol')
            cells[k].append(row)
        check(len(list((F/label/'started').glob('*.json')))==n and len(list((F/label/'accepted').glob('*.json')))==n,'unexplained starts')
        result=dict(BO3=n,panel=label,schedule=h['schedule'],result_index=h['indices'][label],zero_protocol_failures=True,
                 zero_replacements=True,illegal=0,random_fallback=0,timeout=0,crash=0,maximum_framework_round_seconds=max(x['framework_round_seconds'] for x in rows),
                 by_arm={},contrasts_by_opponent={})
        for key in sorted(cells):
            arm,panel,opp,seat=key
            if panel!=label:continue
            check(len(cells[key])=={'A':50,'B':50,'C':100,'D':500,'E':500}[label],'balanced physical seats')
            samples[key]=bootstrap(counts(cells[key]),rng)
            rows_arm=result['by_arm'].setdefault(arm,{})
            rows_arm.setdefault(opp,{})[str(seat)]=summarize(cells[key],samples[key])
        for arm,opps in result['by_arm'].items():
            for opp,data in opps.items():
                ks=[(arm,label,opp,i) for i in range(2)]
                data['both']=summarize(cells[ks[0]]+cells[ks[1]],(samples[ks[0]]+samples[ks[1]])/2)
        if label in 'ABC':
            summary[label],distributions[label]=mean_arms(cells,samples,lambda p,o,i:p==label)
            result['equal']=summary[label]
            for opp in result['by_arm'][BASE]:
                result['contrasts_by_opponent'][opp]={}
                for seat in ('0','1','both'):
                    metric0,_=mean_arms(cells,samples,lambda p,o,i:p==label and o==opp and (seat=='both' or seat==str(i)))
                    result['contrasts_by_opponent'][opp][seat]=metric0['differences']
            if label=='A':
                result['weight_provenance']=meta
                for which,weights0 in meta.items():
                    summary[which],distributions[which]=mean_arms(cells,samples,lambda p,o,i:p=='A',weights0['counts'])
                    result[which]=summary[which]
        else:
            result['direct']={arm:next(iter(opps.values())) for arm,opps in result['by_arm'].items()}
            result['opponent']=BASE if label=='D' else AA
        panels[label]=result
        evidence[label]=locked(f'PANEL_{label}.json',result)
    summary['composite'],distributions['composite']=combine([(w,summary[name],distributions[name]) for name,w in zip('ABC',[.3,.2,.5])])
    groups={}
    cnet={v['id'] for v in load(verify(h['frozen_C']))['opponents'] if v['model_sha256']}
    for name,subset in [('moles',MOLE),('pure_dragapult',PURE),('blaziken',BLAZE),('lopunny',['deffb774eab7']),('clefairy',['27d93fec501f']),('wall',['f7a11c26ea3e'])]:
        groups[name]=mean_arms(cells,samples,lambda p,o,i:p in 'AB' and o in subset)[0]
    groups['excluding_moles']=mean_arms(cells,samples,lambda p,o,i:p in 'AB' and o not in MOLE)[0]
    for seat in (0,1):groups['grass_seat_'+str(seat)]=mean_arms(cells,samples,lambda p,o,i:p=='B' and o==GRASS and i==seat)[0]
    for name,neural in [('C_neural',True),('C_rule',False)]:
        groups[name]=mean_arms(cells,samples,lambda p,o,i:p=='C' and (o in cnet)==neural)[0]
    primary=summary['C']['differences']['B-A']
    result=dict(panels=evidence,comparisons=summary,groups=groups,overlap=overlaps(h),primary=primary,
        supports_B_generalization=primary['pp']>0 and primary['CI95_pp'][0]>0,secondary='All other effects are secondary or exploratory. Bootstrap uncertainty is conditional on these endpoints, one training path each.',
        evaluation_unit='Independent complete BO3 within arm, opponent, physical seat. 20000 resamples. No pairing or engine seed control.',
        D=panels['D']['direct'],E=panels['E']['direct'],weights=meta)
    h['stats']=locked('STATISTICAL_COMPARISON.json',result)
    return result,panels
def choose(h,stats):
    scores={a:v['score'] for a,v in stats['comparisons']['composite']['arms'].items()}
    order=sorted([AA,BB],key=scores.get,reverse=True)
    direct=stats['E'][BB]['both']['score'];tie=abs(scores[AA]-scores[BB])<.003-1e-12
    if tie:
        order=sorted([AA,BB],key=lambda k:(direct if k==BB else 1-direct,stats['comparisons']['C']['arms'][k]['score']),reverse=True)
    gates={}
    for label,arm in [('A-DM4',AA),('B-DM4',BB)]:
        win=stats['D'][arm]['both']
        c=stats['comparisons']['C']['differences'][label]
        tests=dict(D_score=win['score']>=.55,D_lower=win['score_CI'][0]>.5,C_direction=c['pp']>1e-10)
        for key in 'AB':tests[key+'_floor']=stats['comparisons'][key]['differences'][label]['pp']>=-3-1e-10
        for key in ('moles','pure_dragapult'):tests[key+'_floor']=stats['groups'][key]['differences'][label]['pp']>=-5-1e-10
        gates[arm]=dict(scientific_checks=tests,passed=all(tests.values()),failures=[k for k,v in tests.items() if not v],
                     strong_C_evidence=c['CI95_pp'][0]>0,protocol_reliable=True)
    winners=[a for a in order if gates[a]['passed']]
    chosen=winners[0] if winners else order[0]
    h['selection']=locked('CANDIDATE_SELECTION.json',dict(chosen=chosen,composite=scores,tiebreak=tie,ranks=order,gates=gates,
           passes_scientific_gates=bool(winners),status='CHECK_DEPLOYMENT' if winners else 'NOT_PROMOTED',deployment_validation_required=True,
           panels=h['stats'],no_champion_update=True,Kaggle_uploads=0))
    h['status']='selection_complete';print(chosen,scores,stats['primary'],gates)
def run(s,h):
    check(h['status']=='panels_complete','all panels first')
    stats,panels=compute(h)
    from dm5_diagnostic import diagnose
    h['diagnosis']=diagnose(h,stats,panels)
    from dm5_charts import plot
    h['charts']=plot(h)
    choose(h,stats)
if __name__=='__main__':controlled('analysis','engineering',1800,.4,run)
