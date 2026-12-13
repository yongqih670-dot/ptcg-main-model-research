"""Independent long-horizon labels for the prospectively fixed split allocation."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.damage_counter_plan import DamageAllocation, allocation
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import branch, material_check, native_root, source_context
from scripts.target_selection_precision import effect_label, paired_stats


def make_games(engine,origin,token,proposal,hand,worlds,original,snapshot,task,binding,prefix,check):
    from ptcg_lab.opponent_hand_search import Rollout

    default=Rollout(engine)
    pairs=[]
    for world,seed in zip(*worlds,strict=True):
        check()
        scored=[]
        try:
            material_check(world,proposal,hand)
            root=native_root(engine,origin,token,world,seed)
            visible=decision_view(root['observation'],origin)
            program=allocation(visible,engine.cards)
            if not program:
                raise ValueError('Native legal root did not support the bound split allocation')
            changed=DamageAllocation(clone(snapshot),visible,engine.cards,program)
            initial=changed.override(visible,original)
            for action,actor in ((original,clone(snapshot)),(initial,changed)):
                check()
                opponent=BranchOpponent(task,binding,prefix)
                try:
                    result=branch(engine,root,origin,action,actor,opponent,default,seed,check,True,())
                    scored.append({'terminal':result['terminal'],'opponent_prize':result['risk'],'steps':result['steps']})
                except ValueError as error:
                    scored.append({'terminal':None,'reason':str(error)})
                finally:
                    opponent.close()
        except ValueError as error:
            scored=[{'terminal':None,'reason':str(error)} for _ in range(2)]
        finally:
            engine.end()
        pairs.append({'seed':seed,'arms':scored,'pure_target_reorder':False})
    return pairs


def calculate(case,runtime,engine,prior,binding,plan,check,checkpoint):
    from ptcg_lab.direct_hand_agent import DirectHandAgent

    task=case['task']; seat=task['seat']; file=case['source']; step=case['step']
    with gzip.open(verify(file),'rt',encoding='utf-8') as stream:
        replay=json.load(stream)
    aligned,_,raw,frames,history=source_context(replay,file['sha256'])
    player=DirectHandAgent(runtime,seat,task)
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        root=row['observation']
        actual=player.choose(root)
        if actual!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen baseline failed its root prefix')
        if row['step']==step:
            break
    else:
        raise ValueError('The declared root is absent from the source')
    token=raw[step][seat]['observation'].get('search_begin_input')
    if not token or not allocation(root,engine.cards):
        return {'case':case,'unavailable':'native_root_or_program_not_supported'}
    proposal=prior.proposal(player.tracker._pf1_belief,root,player.deck)
    true_hand=target['opponent_hand']
    if proposal is None or proposal.condition(true_hand) is None:
        return {'case':case,'unavailable':'factual_hand_condition_unavailable'}
    prefix=[(obs,a) for k,who,obs,a in history if k<step and who==1-seat]
    snapshot=clone(player)
    key=f"{file['sha256']}:{step}:DH6-split-terminal"
    samples,hand_seeds=proposal.bank(key+':hand-choice','select-compatible',16)
    other=next((w[4] for w in samples if Counter(w[4])!=Counter(true_hand)
                and proposal.condition(w[4]) is not None),None)
    hands={'factual':true_hand}
    if other is not None:
        hands['compatible']=other
    used=set(hand_seeds)|set(case.get('excluded_mechanical_seeds',[]))
    scores={name:[] for name in hands}
    for batch in range(plan['batches_per_hand']):
        for name,hand in hands.items():
            world_key=f'{key}:{name}:{batch}'
            worlds=proposal.bank(world_key,'score-new-terminal',plan['worlds_per_batch'],proposal.condition(hand))
            if set(worlds[1])&used:
                raise ValueError('World random streams for selection, mechanics and labels overlap')
            used.update(worlds[1])
            group=make_games(engine,root,token.encode('ascii'),proposal,hand,worlds,
                            actual,snapshot,task,binding,prefix,check)
            scores[name].append(group)
            checkpoint({'case':case,'hand':name,'batch':batch,'paired_worlds':group})
    metrics={name:paired_stats(sum(blocks,[])) for name,blocks in scores.items()}
    per_bank=[{name:paired_stats(blocks[i]) for name,blocks in scores.items()} for i in range(plan['batches_per_hand'])]
    return {'case':case,'full_label':effect_label(metrics,plan['gap']) if len(metrics)==2 else 'uncertain_missing_compatible_hand',
            'metrics':metrics,'independent_batch_metrics':per_bank,
            'pre_action_visible_summary':{'turn':root['current']['turn'],'counters':root['select']['remainDamageCounter'],
                                           'own_prizes':len(root['current']['players'][seat]['prize']),
                                           'opponent_prizes':len(root['current']['players'][1-seat]['prize'])}}


def worker(path):
    params=read_json(path)
    plan=read_json(verify(params['binding']))
    for r in plan['runtime']:
        verify(r)
    calibration=read_json(verify(plan['calibration_protocol']))
    runtime,engine,prior=components(calibration)
    binding=read_json(verify(calibration['official_formal_binding']))
    root=path.parent
    journal=root/'LABELS.jsonl'
    banks=root/'SCORE_BANKS.jsonl'
    def check():
        if time.time()>params['deadline']-25:
            raise TimeoutError('Frozen split-KO terminal labeling wall limit')
    for i,case in enumerate(params['cases'],1):
        check()
        started=time.monotonic()
        score=calculate(case,runtime,engine,prior,binding,plan,check,lambda checkpoint:append_series(banks,checkpoint))
        append_series(journal,{**score,'elapsed_seconds':time.monotonic()-started})
        atomic_json(root/'PROGRESS.json',{'at':utcnow(),'completed_cases':i,'total_cases':len(params['cases'])})
    atomic_json(root/'RESULT.json',{'labels':ref(journal),'world_bank_receipt':ref(banks) if banks.exists() else None})


def smoke():
    from scripts.target_selection_audit import STUDY

    parent=read_json(STUDY/'PREREGISTRATION.json')
    example={**parent['cases'][9],'step':451}
    calibration=read_json(verify(parent['calibration_protocol']))
    runtime,engine,prior=components(calibration)
    binding=read_json(verify(calibration['official_formal_binding']))
    deadline=time.monotonic()+300
    def check():
        if time.monotonic()>=deadline:
            raise TimeoutError('Archived terminal smoke reached its fixed deadline')
    banks=[]
    result=calculate(example,runtime,engine,prior,binding,{'batches_per_hand':1,'worlds_per_batch':2,'gap':.025},check,banks.append)
    if len(banks)!=2 or any(len(b['paired_worlds'])!=2 for b in banks):
        raise ValueError('The complete split program did not run with both frozen hand conditions')
    output=STUDY/'SPLIT_KO_TERMINAL_FIRST_PROMPT_SMOKE.json'
    if output.exists():
        raise FileExistsError(output)
    atomic_json(output,{'at':utcnow(),'development_only':True,'case':example['slot'],'root_step':451,
                        'new_independent_science_credit':0,'native_technical_pairs':banks,'metrics':result.get('metrics')})
    print(ref(output),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='--smoke':
        smoke()
    else:
        worker(Path(sys.argv[1]).resolve())
