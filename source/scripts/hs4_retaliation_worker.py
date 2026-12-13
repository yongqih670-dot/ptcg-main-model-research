"""Audit historical next-turn retaliation at the same factual entry point."""
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from random import Random
import sys
import time
from zipfile import ZipFile

import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_replay_audit import (decision_view,exact_world,force_teacher,old_turn,permuted_world,
                                       reconcile_visible,terminal_suffix,visible_resources)
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref,verify
from scripts.hs4_response_fit import finalize,worker_inputs


def audit_entry(engine,origin,token,world,chain,boundary,proposal,condition,resources,predictor,policy,cfg,key,check):
    result={'exact':[],'permuted':[],'public_repaired':[],'value_pairs':[],'root_verified':False}
    n=cfg['worlds']; limit=cfg['next_turn_action_limit']; want=Random('audit:'+key)
    seeds=[want.getrandbits(32) for _ in range(n)]
    for i,seed in enumerate(seeds):
        check()
        try:
            root=engine.begin(token.encode('ascii'),world)
            first,_=reconcile_visible(decision_view(origin,origin),decision_view(root['observation'],origin),({},{}))
            if first!='matched':
                result['root_mismatch']=first
                return result
            result['root_verified']=True
            teacher,witness=force_teacher(engine,root,origin,chain,boundary,policy,seed,check)
            old,_,_=old_turn(engine,root,origin,policy,seed,limit,check)
            first=teacher.get('first')
            rescue=None
            if first is not None:
                prefix=chain[:first['index']+1]
                rescue,_,_=old_turn(engine,root,origin,policy,seed,limit,check,teacher_prefix=prefix)
            result['exact'].append({'teacher':teacher,'old':old,'first_divergence_rescue':rescue})
        finally:
            engine.end()
        for key2,alternate in [('permuted',permuted_world(world,Random(f'perm:{key}:{i}')))]:
            try:
                root=engine.begin(token.encode('ascii'),alternate)
                # Visibility coverage is kept distinct from model execution coverage.
                status,_=reconcile_visible(decision_view(origin,origin),decision_view(root['observation'],origin),({},{}))
                old,_,_=old_turn(engine,root,origin,policy,seed,limit,check) if status=='matched' else (None,None,None)
                result[key2].append(old)
            finally:
                engine.end()
        if i<cfg['value_worlds']:
            keep=tuple(r['unshuffled_draw_count'] for r in resources)
            tailored=permuted_world(world,Random(f'value:{key}:{i}'),keep)
            try:
                root=engine.begin(token.encode('ascii'),tailored)
                teacher,path=force_teacher(engine,root,origin,chain,boundary,policy,seed,check)
                old,old_state,_=old_turn(engine,root,origin,policy,seed,limit,check)
                if path is not None and old_state is not None:
                    suffix=Random(f'suffix:{key}:{i}').getrandbits(32)
                    if suffix in seeds:
                        raise ValueError('Short and terminal RNG streams intersected')
                    scores=[terminal_suffix(engine,state,origin,predictor,suffix,cfg['terminal_actions'],cfg['terminal_turns'],check)
                            for state in (path,old_state)]
                    result['value_pairs'].append({'teacher':scores[0],'old':scores[1]})
                else:
                    result['value_pairs'].append({'teacher':None,'old':None,'teacher_status':teacher['status']})
            finally:
                engine.end()
    if proposal is not None and condition is not None:
        worlds,_=proposal.bank('repaired:'+key,'score-current-hand',n,condition)
        for seed,alternate in zip(seeds,worlds,strict=True):
            check()
            try:
                root=engine.begin(token.encode('ascii'),alternate)
                status,_=reconcile_visible(decision_view(origin,origin),decision_view(root['observation'],origin),({},{}))
                old,_,_=old_turn(engine,root,origin,policy,seed,limit,check) if status=='matched' else (None,None,None)
                result['public_repaired'].append(old)
            finally:
                engine.end()
    return result


def run_source(archives,subject,context,cfg,check):
    repair,spec,engine,predictor,policy=context
    digest,replay=source_episode(archives,subject)
    aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=subject['source_SHA256'] or trajectory_sha(aligned)!=subject['public_trajectory_SHA256']:
        raise ValueError('Paired retaliation source hash differs')
    facts=replay['steps'][0][0]['visualize']; seat=subject['candidate_seat']; opponent=1-seat
    indexed={actor['step']:(i,actor,target) for i,(actor,target) in enumerate(aligned)}
    entries={}
    for i,(actor,target) in enumerate(aligned):
        if actor['seat']==opponent:
            cur=actor['observation']['current']
            entries.setdefault((actor['round'],cur['turn']),i)
    start_turns={i for sampled in subject['roots'] if (i:=entries.get((sampled['round'],sampled['turn']+1))) is not None}
    all_needed=start_turns|{indexed[r['step']][0] for r in subject['roots']}
    current_beliefs=[IndexedHandBelief(spec['opponent_deck_priors']) for _ in range(2)]
    proposals={}
    for i,(actor,target) in enumerate(aligned):
        if i>max(all_needed):
            break
        view=actor['observation']; who=actor['seat']; belief=current_beliefs[who]
        belief.update(view)
        if i in all_needed:
            proposal=repair.proposal(belief,view,actor['own_deck'])
            proposals[i]=(proposal,proposal.condition(target['opponent_hand']) if proposal else None)
    output=[]
    for sample in subject['roots']:
        check()
        orig_id,orig,target=indexed[sample['step']]; orig_view=orig['observation']; rid=target['visual_index']; terminal=target['terminal_visual_index']
        if target['public_sha256']!=sample['public_sha256']:
            raise ValueError('Original Boss or Judge public root differs')
        turn=sample['turn']+1
        end_index=next(i for i in range(rid+1,terminal+1) if i==terminal or facts[i]['current']['turn']>turn)
        origin_prizes=len(facts[rid]['current']['players'][opponent]['prize'])
        recomputed=origin_prizes-len(facts[end_index]['current']['players'][opponent]['prize'])
        prior,prior_truth=proposals[orig_id]
        record={**sample,'window_net_prizes_from_A_root':recomputed,'historical_label_agreement':(recomputed>0)==sample['factual'],
                'A_root_proposal':prior is not None,'A_root_current_hand_supported':prior_truth is not None,'anchor_status':'no_entry'}
        i=entries.get((sample['round'],turn))
        if i is None:
            output.append(record); continue
        entry,start=aligned[i]; origin=entry['observation']; start_idx=start['visual_index']; full=facts[start_idx]['current']
        start_prize=len(full['players'][opponent]['prize']); total=start_prize-len(facts[end_index]['current']['players'][opponent]['prize'])
        chain=[]
        for a,y in aligned[i:]:
            if a['round']!=entry['round'] or a['observation']['current']['turn']!=turn:
                break
            frame=facts[y['visual_index']+1]
            chain.append({'observation':a['observation'],'action':frame['selected'],'after_logs':frame['logs']})
        boundary=facts[end_index]['current']
        literal=sum(log['type']=='MoveCard' and log.get('playerIndex')==opponent and log.get('fromArea')==6 and log.get('toArea')==2
                    for slot in chain for log in slot['after_logs'])
        record.update(entry_step=entry['step'],entry_turn=turn,factual_entry_prizes=total,factual_prior_prizes=origin_prizes-start_prize,
                     literal_prize_to_hand=literal,factual_actions=len(chain))
        # Both trajectory arms use the same exact frame; factual hidden arrays never enter a policy feature.
        known=exact_world(origin,full); token=replay['steps'][entry['step']][opponent]['observation'].get('search_begin_input')
        if not token or not chain:
            record['anchor_status']='missing_token_or_actions'; output.append(record); continue
        needed=[visible_resources(chain,who,full['players'][who]['hand'],full['players'][who]['deck']) for who in (opponent,seat)]
        record['resources']=needed[0]
        if prior:
            initial={c['serial']:c['id'] for c in facts[rid]['current']['players'][opponent]['hand']}
            used=Counter()
            serials=set()
            for action in chain:
                for log in action['after_logs']:
                    serial=log.get('serial')
                    if (log.get('playerIndex')==opponent and serial in initial and serial not in serials
                            and (log['type'] in ('Play','Attach','Evolve') or log['type']=='MoveCard' and log.get('fromArea')==2)):
                        used[initial[serial]]+=1; serials.add(serial)
            public,_=prior.bank(f'resource:{digest}:{sample["step"]}','select-public',cfg['resource_worlds'])
            record['public_start_resources']={'relevant_cards':used.total(),'supported_worlds':sum(not(used-Counter(w[4])) for w in public),
                                              'worlds':len(public)}
        belief,condition=proposals[i]
        record['anchored']=audit_entry(engine,origin,token,known,chain,{'turn':boundary['turn'],'result':boundary['result'],'prizes':total},
             belief,condition,needed,predictor,policy,cfg,f'{digest}:{sample["step"]}:{entry["step"]}',check)
        record['anchor_status']='complete' if record['anchored']['root_verified'] else 'native_root_mismatch'
        output.append(record)
    return {**subject,'roots':output}


def main():
    torch.set_num_threads(1)
    _,job,output,protocol,roster,archives,deadline=worker_inputs('HS4_retaliation_development')
    if len(archives)!=2:
        raise ValueError('Both exact, per-domain development archives are required')
    cases=read_json(verify(protocol['development_sources']))['subjects']
    context=load_models(protocol,roster,roster['linux_native']); journal=output/'AUDITED_BO3.jsonl'; done=0
    def check():
        if time.time()>=deadline:
            raise TimeoutError('Fact-route audit reached the bounded scientific window')
    with ExitStack() as stack:
        zips=[stack.enter_context(ZipFile(source)) for source in archives]
        for i,subject in enumerate(cases,1):
            row=run_source(zips,subject,context,protocol['audit'],check)
            done+=len(row['roots']); append_series(journal,row)
            if i==1 or i%4==0 or i==len(cases):
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':'factual_route_audit','audited_source_BO3':i,'target_source_BO3':len(cases),
                                                 'audited_roots':done,'optimizer_steps':0,'fresh_holdout_opened':0})
    finalize(job,output,{'complete':True,'protocol':protocol['self_ref'],'source_BO3':len(cases),'root_count':done,
        'source_journal':ref(journal),'fresh_holdout_opened':0,'optimizer_steps':0,'formal_BO3':0})


if __name__=='__main__':
    main()
