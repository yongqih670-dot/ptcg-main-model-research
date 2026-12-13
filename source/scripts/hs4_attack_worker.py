"""Score one public attack replacement on a frozen independent source panel."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs3_hand_reset import IncompatiblePublicRoot
from ptcg_lab.hs4_attack import attack_candidate,matched_native_root
from ptcg_lab.hs4_attack_damage import native_attack
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_boss_worker import bank
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import priority,ref,verify
from scripts.hs4_response_fit import finalize,worker_inputs


def factual_action(replay,step,seat):
    out=replay['steps'][step+1][seat]['action']
    return out['action'] if isinstance(out,dict) else out


def scan(archive,subject,seen,engine,cfg):
    digest,replay=source_episode([archive],subject)
    aligned,_=extract_aligned(replay,digest,native_archive=True); trajectory=trajectory_sha(aligned)
    seat=subject['candidate_seat']; opportunities=[]; turns=set()
    duplicate=digest in seen or trajectory in seen
    seen.update([digest,trajectory])
    if not duplicate:
        for actor,anchor in aligned:
            if actor['seat']!=seat:
                continue
            obs=actor['observation']; turn=(actor['round'],obs['current']['turn'])
            if turn in turns:
                continue
            step=actor['step']; action=factual_action(replay,step,seat)
            candidate=attack_candidate(obs,engine.attacks,action)
            if candidate:
                opportunities.append({**candidate,'step':step,'A_action':action,'round':turn[0],'turn':turn[1],
                                      'public_sha256':anchor['public_sha256']})
                turns.add(turn)
    rewards=replay['rewards']; base=rewards[seat]
    return {**subject,'source_SHA256':digest,'public_trajectory_SHA256':trajectory,'duplicate':duplicate,
            'result':'win' if base>0 else 'loss' if base<0 else 'draw','opportunities':opportunities}


def panel(rows,settings):
    seed=settings['root_seed']; groups=defaultdict(list)
    for row in rows:
        if row['opportunities']:
            digest=row['source_SHA256']
            chosen=min(row['opportunities'],key=lambda r:priority(f'attack-root:{seed}:{digest}:{r["step"]}'))
            groups[row['opponent_id'],row['candidate_seat']].append({**row,'selected':chosen})
    for key,g in groups.items():
        g.sort(key=lambda r:priority(f'attack-BO3:{seed}:{r["source_SHA256"]}'),reverse=True)
    result=[]
    while len(result)<settings['max_roots'] and any(groups.values()):
        for group in sorted(groups):
            if groups[group] and len(result)<settings['max_roots']:
                result.append(groups[group].pop())
    return result


def native_pair(engine,root,obs,actions,seed,limit):
    readouts=[native_attack(engine,root,obs,action,seed,limit) for action in actions]
    a,b=readouts
    strict=bool(a['complete'] and b['complete'] and b['lethal_discard'] and not a['lethal_discard'])
    return {'A':a,'alternative':b,'strict_missed_KO':strict}


def replay_and_score(archive,subject,roster,context,cfg,policy_seed,shared,check):
    repair,spec,engine,_,responder=context; selected=subject['selected']
    digest,replay=source_episode([archive],subject); aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=subject['source_SHA256'] or trajectory_sha(aligned)!=subject['public_trajectory_SHA256']:
        raise ValueError('Independent attack source SHA differs after the frozen census')
    seat=subject['candidate_seat']; base=ZoneMemoryAgent(roster['A'],seat,policy_seed+2*subject['series_id']+seat)
    if shared:
        base.model,base.features=shared
    belief=IndexedHandBelief(spec['opponent_deck_priors']); calls=0
    for actor,anchor in aligned:
        current_step=actor['step']
        if current_step>selected['step']:
            break
        if actor['seat']!=seat:
            continue
        check(); obs=actor['observation']; action,_=base.choose_with_decision(obs); calls+=1
        if not shared:
            shared[:]=[base.model,base.features]
        if action!=factual_action(replay,current_step,seat):
            raise ValueError('The reconstructed A differs from its frozen source action')
        belief.update(obs)
        if current_step!=selected['step']:
            continue
        candidate=attack_candidate(obs,engine.attacks,action)
        if (anchor['public_sha256']!=selected['public_sha256'] or not candidate or
                any(selected[key]!=value for key,value in candidate.items()) or selected['A_action']!=action):
            raise ValueError('Public attack trigger changed after the preregistered census')
        result=score_branches(repair.proposal(belief,obs,base.deck),engine,obs,
            replay['steps'][current_step][seat]['observation'].get('search_begin_input'),base,
            (action,[candidate['alternative']]),responder,cfg,f'{digest}:{current_step}',check)
        base.close()
        return {**subject,'A_parity_calls':calls,**result}
    base.close()
    raise ValueError('The selected attack decision was not found in the reconstructed source')


def score_branches(proposal,engine,obs,token,base,actions,responder,cfg,key,check):
    out={'status':'missing_native_token' if not token else 'unsupported_public_worlds','mechanics':[],'banks':{}}
    if not proposal or not token:
        return out
    m_worlds,m_seeds=proposal.bank(f'attack-mechanics:{cfg["mechanics_seed"]}:{key}','score-public',cfg['mechanics_worlds'])
    t_worlds,t_seeds=proposal.bank(f'attack-terminal:{cfg["terminal_seed"]}:{key}','score-public',cfg['terminal_worlds'])
    if set(m_seeds)&set(t_seeds):
        raise ValueError('Attack mechanics and outcome RNG collided')
    memory=memory_snapshot(base)
    try:
        for i,(world,seed) in enumerate(zip(m_worlds,m_seeds,strict=True)):
            check()
            try:
                root=engine.begin(token.encode('ascii'),world)
                status=matched_native_root(root,obs)
                if status!='matched':
                    out['mechanics'].append({'world_slot':i,'status':status,'strict_missed_KO':False})
                    continue
                pair=native_pair(engine,root,obs,actions,seed,cfg['mechanics_actions'])
                out['mechanics'].append({'world_slot':i,'status':'matched',**pair})
            finally:
                engine.end()
        plans=[('A',tuple(action),None) for action in actions]
        for name,policy in (('old_responder',responder),('rule_responder',None)):
            _,scored=bank(engine,obs,token,plans,[0,1],t_worlds,t_seeds,base,policy,cfg,True,check)
            out['banks'][name]={'A':scored['0'],'alternative':scored['1']}
        out['status']='complete'
    except IncompatiblePublicRoot:
        out['status']='native_incompatible'
    finally:
        assert_memory(memory,memory_snapshot(base))
    return out


def main():
    torch.set_num_threads(1)
    params,job,out,cfg,roster,paths,deadline=worker_inputs('HS4_attack_holdout')
    if len(paths)!=1:
        raise ValueError('Attack panel requires exactly one new resident archive')
    manifest=read_json(verify(params['fresh_slot_manifest']))
    schedule=read_json(verify(cfg['fresh_schedule']))
    exclusion=read_json(verify(params['attack_full_exclusions']))
    if (exclusion['preexisting_exclusion']!=cfg['exclusion_index'] or exclusion['prior_inventory']!=cfg['prior_inventory']
            or exclusion['known_all']!=2568 or manifest['schedule']!=cfg['fresh_schedule']
            or len(manifest['subjects'])!=cfg['development']['sources']):
        raise ValueError('Attack source or full de-duplication contract changed')
    seen=set(exclusion['keys']); settings=cfg['development']; subjects=manifest['subjects']; rows=[]
    context=load_models(cfg,roster,roster['linux_native']); engine=context[2]
    census=out/'FRESH_CENSUS.jsonl'; score=out/'ATTACK_PAIRS.jsonl'; selected=out/'FIXED_PANEL.json'
    def check():
        if time.time()>=deadline:
            raise TimeoutError('Paired attack scoring reached its work reserve')
    with ZipFile(paths[0]) as archive:
        for i,subject in enumerate(subjects,1):
            check()
            row=scan(archive,subject,seen,engine,settings)
            rows.append(row); append_series(census,row)
            if i in (1,len(subjects)) or i%32==0:
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':'public_source_census','sources_read':i,
                    'total_sources':len(subjects),'paired_results_read':0})
        cases=panel(rows,settings)
        atomic_json(selected,{'protocol':cfg['self_ref'],'source_census':ref(census),'subjects':cases,
            'duplicates':sum(r['duplicate'] for r in rows),'trigger_sources':sum(bool(r['opportunities']) for r in rows)})
        score.touch(exist_ok=False); shared=[]
        for i,subject in enumerate(cases,1):
            row=replay_and_score(archive,subject,roster,context,cfg['native'],schedule['policy_seed'],shared,check)
            append_series(score,row)
            if i in (1,len(cases)) or i%4==0:
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':'paired_native_attack_resolution','paired_BO3':i,
                    'paired_target':len(cases),'completed_source_BO3':len(rows)})
    finalize(job,out,{'complete':True,'protocol':cfg['self_ref'],'exclusion_index':params['attack_full_exclusions'],
        'schedule':cfg['fresh_schedule'],'source_count':len(rows),'scored_count':len(cases),'source_census':ref(census),
        'fixed_panel':ref(selected),'pair_journal':ref(score),'optimizer_steps':0,'formal_BO3':0})


if __name__=='__main__':
    main()
