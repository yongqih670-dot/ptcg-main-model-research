"""Fixed public-action census and whole-BO3 matched loss associations."""
from collections import Counter,defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import time
from zipfile import ZipFile

os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_loss_choices import MECHANISMS,score_options,strata_fields
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_loss_control import LOSS
from scripts.hs4_register import AUTONOMY,priority,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle


def screen_source(archives,row,meta):
    digest,replay=source_episode(archives,row); current,_=extract_aligned(replay,digest,native_archive=True)
    traj=trajectory_sha(current)
    if digest!=row['source_SHA256'] or (row['known_trajectory_SHA256'] and traj!=row['known_trajectory_SHA256']):
        raise ValueError('Selected replay differs from previously authenticated source')
    seat=row['candidate_seat']; outcomes={g['round']:('draw' if g['winner']==2 else 'win' if g['winner']==seat else 'loss') for g in row['games']}
    series=[]; used=set(); steps=replay['steps']; calls=0
    for actor,target in current:
        if actor['seat']!=seat:
            continue
        calls+=1
        obs=actor['observation']; nxt=steps[actor['step']+1][seat]['action']; action=nxt['action'] if isinstance(nxt,dict) else nxt
        for mechanism,m in score_options(obs,meta,action).items():
            turn=obs['current']['turn']; key=(actor['round'],turn,mechanism)
            if key in used:
                continue
            used.add(key)
            series.append({'mechanism':mechanism,**m,'round':actor['round'],'turn':turn,'step':actor['step'],
                'A_action':action,'public_SHA256':target['public_sha256'],'game':outcomes[actor['round']],
                'search_token':bool(steps[actor['step']][seat]['observation'].get('search_begin_input')),**strata_fields(obs)})
    return {**row,'public_trajectory_SHA256':traj,'aligned_A_calls':calls,'events':series}


def cells(rows,mechanism):
    return sorted({(row['opponent_id'],row['candidate_seat'],e['phase'],e['prizes'],*e['resources'])
                   for row in rows for e in row['events'] if e['mechanism']==mechanism and e['game']!='draw'})


def weighted_reports(rows,weights,cfg,mechanism):
    matchup=cells(rows,mechanism); code={k:i for i,k in enumerate(matchup)}; width=len(matchup)
    strata=defaultdict(list); risks=[]; packs=[]; per=defaultdict(Counter); labels=Counter(); alternatives=Counter()
    for i,row in enumerate(rows):
        seat=row['candidate_seat']; opp=row['opponent_id']; key=(row['cohort'],opp,seat); strata[key].append(i)
        events=[e for e in row['events'] if e['mechanism']==mechanism]
        exposed=any(e['risk'] for e in events); risks.append(exposed)
        vector=np.zeros((width,4))
        for e in events:
            if e['game']!='draw':
                cell=(opp,seat,e['phase'],e['prizes'],*e['resources']); side=0 if e['game']=='loss' else 2
                vector[code[cell],side:side+2]+=np.array([e['risk'],1.])
            alternatives['risk_roots']+=e['risk']; alternatives['token_risk_roots']+=e['risk'] and e['search_token']
        loss=row['result']=='loss'; win=row['result']=='win'
        simple=[exposed,1.,exposed and loss,loss,exposed and win,win,bool(events),sum(e['risk'] for e in events),len(events)]
        packs.append(np.concatenate((simple,vector.ravel())))
        labels[row['result']]+=1 if exposed else 0
        for group,k in (('opponent',opp),('seat',str(seat))):
            per[group+'/'+k].update(BO3=1,risk_BO3=int(exposed),risk_turns=simple[-2])
    pack=np.asarray(packs); n=cfg['bootstrap_replicates']; total=np.zeros(pack.shape[1]); sim=np.zeros((n,pack.shape[1]))
    rng=np.random.default_rng(cfg['bootstrap_seed']); cohort={'combo':.75,'value':.25}
    for (name,opp,_),slots in sorted(strata.items()):
        count=len(slots); weight=cohort[name]*weights[opp]/(2*count); values=pack[slots]
        total+=weight*values.sum(axis=0)
        sim+=weight*(rng.multinomial(count,[1/count]*count,size=n)@values)

    def metric(point,samples):
        samples=samples[np.isfinite(samples)]
        return {'mean':float(point),'CI95':np.quantile(samples,[.025,.975]).tolist()} if len(samples) and np.isfinite(point) else None
    with np.errstate(invalid='ignore',divide='ignore'):
        def ratio(a,b):return metric(total[a]/total[b],sim[:,a]/sim[:,b])
        celltotal=total[9:].reshape((width,4)); a,b,c,d=celltotal.T
        matched=(b>0)&(d>0)
        mass=np.zeros(width); mass[matched]=2*b[matched]*d[matched]/(b[matched]+d[matched])
        if mass.sum():
            cases=sim[:,9:].reshape(n,width,4); A,B,C,D=(cases[:,:,i] for i in range(4))
            diff=np.divide(A,B,out=np.zeros_like(A),where=B>0)-np.divide(C,D,out=np.zeros_like(C),where=D>0)
            sample_mass=(B>0)*(D>0)*mass
            boot=(diff*sample_mass).sum(axis=1)/sample_mass.sum(axis=1)
            point=np.sum((a[matched]/b[matched]-c[matched]/d[matched])*mass[matched])/mass.sum()
            association=metric(point,boot)
            common=(b[matched]+d[matched]).sum()/(b+d).sum()
        else:
            association=None; common=0.
    return {'risk_BO3':sum(risks),'raw_risk_BO3_by_actual_series_result':dict(labels),'raw':dict(alternatives),
            'risk_BO3_rate':ratio(0,1),'risk_in_BO3_losses':ratio(2,3),'risk_in_BO3_wins':ratio(4,5),
            'eligible_BO3_rate':ratio(6,1),'risk_turns_per_BO3':ratio(7,1),
            'adjusted_excess_risk_on_game_losses':association,'matched_turn_fraction':float(common),
            'strata':{k:dict(v) for k,v in per.items()}}


def choose_panel(rows,ranked,cfg):
    selected={}
    for mechanism in ranked:
        pool=defaultdict(list)
        for row in rows:
            events=[e for e in row['events'] if e['mechanism']==mechanism and e['risk'] and e['search_token']]
            if not events:
                continue
            digest=row['source_SHA256']; choice=min(events,key=lambda e:priority(f'case:{mechanism}:{digest}:{e["step"]}'))
            pool[row['opponent_id'],row['candidate_seat']].append((row,choice))
        for key,records in pool.items():
            records.sort(key=lambda rr:priority(f'case-BO3:{mechanism}:{rr[0]["source_SHA256"]}'),reverse=True)
        done=0
        while done<cfg['paired_BO3_per_mechanism'] and any(pool.values()):
            for k in sorted(pool):
                if pool[k] and done<cfg['paired_BO3_per_mechanism']:
                    row,choice=pool[k].pop(); ident=row['source_SHA256']; fields={k:v for k,v in row.items() if k!='events'}
                    selected.setdefault(ident,{**fields,'roots':[]})['roots'].append(choice); done+=1
    return [selected[k] for k in sorted(selected)]


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); phase=state['forward_phases']['HS4']['losses']
        if phase['status']!='screen_admitted':
            raise ValueError('Only the sealed development source sample can enter screening')
        cfg=read_json(verify(phase['protocol'])); dev=read_json(verify(phase['development_sources'])); roster=read_json(verify(cfg['source_roster']))
        for binding in cfg['runtime_bindings']:
            verify(binding)
        md=read_json(verify(cfg['card_metadata'])); meta=({x['cardId']:x for x in md['cards']},{x['attackId']:x for x in md['attacks']})
        journal=LOSS/'SCREEN_BO3.jsonl'
        if journal.exists():
            raise ValueError('Expected a new immutable census journal')
        rows=[]
        with ExitStack() as stack:
            archives=[stack.enter_context(ZipFile(ROOT/b['path'])) for b in dev['archives']]
            for i,row in enumerate(dev['subjects'],1):
                if time.monotonic()-start>=cfg['runtime']['screen_seconds']:
                    raise TimeoutError('Census reached its hard CPU cap')
                result=screen_source(archives,row,meta); rows.append(result); append_series(journal,result)
                if i==1 or i%32==0:
                    print(json.dumps({'complete_BO3':i,'total_BO3':len(dev['subjects'])}),flush=True)
        if len({r['public_trajectory_SHA256'] for r in rows})!=len(rows):
            raise ValueError('Canonical trajectory duplicates need reconciliation before ranking')
        parameters=cfg['screen']; reports={m:weighted_reports(rows,roster['opponent_weights'],parameters,m) for m in MECHANISMS}
        def eligible(r):
            return (r['risk_BO3']>=parameters['minimum_risk_BO3']
                    and sum(bool(v['risk_BO3']) for k,v in r['strata'].items() if k.startswith('opponent/'))>=parameters['minimum_opponents']
                    and all(r['strata'][f'seat/{s}']['risk_BO3']>=parameters['minimum_per_seat'] for s in (0,1)))
        def priority_score(m):
            r=reports[m]; association=r['adjusted_excess_risk_on_game_losses']; rate=r['risk_BO3_rate']['mean']
            return ((association['mean'] if association else 0.)*rate,rate,m)
        ranked=sorted((m for m in reports if eligible(reports[m])),key=priority_score,reverse=True)[:parameters['paired_max_mechanisms']]
        candidates=choose_panel(rows,ranked,parameters)
        panel=LOSS/'PAIRED_SOURCES.json'; target=LOSS/'SCREEN_RESULTS.json'
        atomic_json(panel,{'at':utcnow(),'protocol':phase['protocol'],'census':ref(journal),'archives':dev['archives'],'subjects':candidates,'selected_mechanisms':ranked})
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'development_BO3':len(rows),'census':ref(journal),
            'ranked_for_native':ranked,'metrics':reports,'paired_sources':ref(panel),
            'paired_root_counts':dict(Counter(r['mechanism'] for row in candidates for r in row['roots'])),
            'CPU_seconds':time.monotonic()-start,'fresh_validation_opened':0})
        phase.update(status='screen_archived',screen=ref(target),paired_sources=ref(panel))
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in (journal,panel,target))/2**30
        state.update(current_phase='HS4_LOSSES_SCREEN_ARCHIVED',next_action='Run fixed one-action paired counterfactuals'); save(state)
        print(json.dumps({'screen':ref(target),'ranked':ranked,'counts':read_json(target)['paired_root_counts']}),flush=True)


if __name__=='__main__':
    main()
