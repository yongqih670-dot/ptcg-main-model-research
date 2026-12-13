"""Authenticate and replay the 31 previously identified attack-clue BO3."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
from random import Random
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs3_hand_reset import paired_native_engine
from ptcg_lab.hs4_attack import (accumulator,apply_logs,attack_boundary,attack_candidate,matched_native_root,
                                 measure,native_attack)
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_loss_choices import active_card
from ptcg_lab.hs4_replay_audit import exact_world,permuted_world
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import AUTONOMY,BASE,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle

ATTACK=BASE/'attack-ko-20261124'


def load():
    state=read_json(AUTONOMY/'state.json'); idle(state)
    return state,state['forward_phases']['HS4']['attack']


def publish(state,stage,next_action,began,files):
    used=state['budget_used']
    used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
    used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    state.update(current_phase='HS4_ATTACK_'+stage,next_action=next_action)
    save(state)


def register(created):
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); h=state['forward_phases']['HS4']
        previous=h['losses']
        if 'attack' in h or previous['goal']['status']!='complete' or previous['status']!='closed_no_component_admitted':
            raise ValueError('Expected the sealed frozen-A loss audit and a new Goal')
        close=read_json(verify(previous['closure']))
        original=read_json(verify(previous['original_screen_protocol']))
        screen=read_json(verify(previous['screen']))
        rows=[]
        for line in verify(screen['census']).read_bytes().splitlines():
            row=json.loads(line)
            candidates=[event for event in row['events'] if event['risk'] and event['mechanism']=='attack_damage']
            if candidates:
                rows.append({**{k:v for k,v in row.items() if k!='events'},'roots':candidates})
        if (len(rows)!=31 or sum(len(row['roots']) for row in rows)!=36 or
                len({row['source_SHA256'] for row in rows})!=31):
            raise ValueError('Historic clue anchors differ from the earlier 31-source audit')
        ATTACK.mkdir()
        auth=ATTACK/'AUTHORITY.json'; fixed=ATTACK/'HISTORY_SOURCES.json'; target=ATTACK/'HISTORY_PROTOCOL.json'
        atomic_json(auth,{'at':utcnow(),'thread_id':OWNER,'goal_created_unix':created,
            'request':'Direct 2026-11-24 user request. Test the 31 frozen-A attack KO clues in CABT, preregister fresh seat-balanced paired sources, and change only attack selection if prospectively supported. Measure and adjust the ordinary budget as needed.',
            'source_closure':previous['closure']})
        old=read_json(verify(previous['development_sources']))
        atomic_json(fixed,{'at':utcnow(),'prior_census':screen['census'],'archives':old['archives'],'subjects':rows})
        inherited=('card_metadata','response_model','source_roster','repair_protocol','base_diagnostic_protocol','fresh_schedule','exclusion_index')
        atomic_json(target,{**{k:original[k] for k in inherited},'at':utcnow(),'authority':ref(auth),'bound_history':ref(fixed),
            'prior_inventory':previous['inventory'],'prior_closure':previous['closure'],'runtime_bindings':[ref(ROOT/name) for name in (
                'scripts/hs4_attack_history.py','ptcg_lab/hs4_attack.py','ptcg_lab/hs4_replay_audit.py','ptcg_lab/hs3_hand_reset.py')],
            'method':'Authenticate every original root and reproduced legal ordered menu. Record factual replay attack resolution, then compare original/one fixed legal alternative under exact current resources on a native historical audit. Repeat with the deck order permuted. Mandatory prompts use the same fixed legal policy. No action after the attacked turn boundary is credited. Record movement without lethal evidence separately. Historical hidden cards are isolated diagnostic labels only.',
            'native':{'historical_worlds':4,'world_seed':2026112420,'action_limit':64},
            'runtime':{'history_seconds':600}})
        used=state['budget_used']
        h['attack']={'authority':ref(auth),'protocol':ref(target),'history_protocol':ref(target),'status':'history_admitted','runs':{},
            'baseline_budget_used':dict(used),'goal':{'thread_id':OWNER,'created_unix':created,'status':'active'}}
        publish(state,'HISTORY_REGISTERED','Replay the verified historical attack windows',began,[auth,fixed,target])
        print(json.dumps({'protocol':ref(target),'historic_BO3':len(rows),'roots':36,'previous_science_active':close['new_science_active']}),flush=True)


def factual_window(frames,anchor,origin):
    cur=origin['current']; seat=cur['yourIndex']; turn=cur['turn']
    result=accumulator(active_card(cur['players'][1-seat]))
    for pos in range(anchor['visual_index']+1,anchor['terminal_visual_index']+1):
        frame=frames[pos]; apply_logs(result,frame['logs'])
        final={'current':frame['current'],'select':frame['select']}
        if attack_boundary(final,turn,seat):
            return measure(result,origin,final,seat,True)
    return measure(result,origin,final,seat,False)


def strict_missed(pair):
    old,alt=(pair[n] for n in ('A','alternative'))
    return bool(old['complete'] and alt['complete'] and alt['lethal_discard'] and not old['lethal_discard'])


def historical_source(archives,subject,engine,cfg,check):
    digest,replay=source_episode(archives,subject); aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=subject['source_SHA256'] or trajectory_sha(aligned)!=subject['public_trajectory_SHA256']:
        raise ValueError('Original replay identity differs')
    frames=replay['steps'][0][0]['visualize']; index={a['step']:(a,t) for a,t in aligned}; roots=[]
    for sample in subject['roots']:
        check()
        actor,target=index[sample['step']]; origin=actor['observation']; seat=actor['seat']
        if target['public_sha256']!=sample['public_SHA256'] or seat!=subject['candidate_seat']:
            raise ValueError('Original historical action root differs')
        proposal=attack_candidate(origin,engine.attacks,sample['A_action'])
        if not proposal or proposal['alternative']!=sample['alternative']:
            raise ValueError('Original legal alternate attack differs from the frozen clue')
        factual=factual_window(frames,target,origin)
        token=replay['steps'][actor['step']][seat]['observation'].get('search_begin_input')
        out={**sample,**proposal,'status':'missing_native_token','factual_resolution':factual,'native':[]}
        if not token:
            roots.append(out); continue
        full=frames[target['visual_index']]['current']; world=exact_world(origin,full)
        rng=Random(f'history-attack:{cfg["world_seed"]}:{digest}:{actor["step"]}')
        for i in range(cfg['historical_worlds']):
            current_world=permuted_world(world,rng) if i else world; seed=rng.getrandbits(32)
            try:
                root=engine.begin(token.encode('ascii'),current_world); matched=matched_native_root(root,origin)
                out['status']=matched
                if matched!='matched':
                    break
                pair={name:native_attack(engine,root,origin,action,seed,cfg['action_limit']) for name,action in
                      (('A',sample['A_action']),('alternative',[sample['alternative']]))}
                out['native'].append({'world':'permuted_future' if i else 'historical_hidden_zones',**pair,'strict_missed_KO':strict_missed(pair)})
            finally:
                engine.end()
        out['baseline_damage_and_KO_matches_replay']=bool(out['native'] and all(
            out['native'][0]['A'][field]==factual[field] for field in ('logged_damage','lethal_discard','prizes')))
        roots.append(out)
    return {**subject,'roots':roots}


def audit():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='history_admitted':
            raise ValueError('Historical audit is not admitted')
        cfg=read_json(verify(phase['protocol'])); sources=read_json(verify(cfg['bound_history'])); roster=read_json(verify(cfg['source_roster']))
        for binding in cfg['runtime_bindings']:
            verify(binding)
        engine=paired_native_engine(verify(roster['windows_native']).resolve())
        journal=ATTACK/'HISTORY_BO3.jsonl'
        if journal.exists():
            raise FileExistsError(journal)
        def check():
            if time.monotonic()-began>=cfg['runtime']['history_seconds']:
                raise TimeoutError('Historical native diagnosis reached its hard ceiling')
        results=[]
        with ExitStack() as stack:
            archives=[stack.enter_context(ZipFile(ROOT/item['path'])) for item in sources['archives']]
            for i,subject in enumerate(sources['subjects'],1):
                row=historical_source(archives,subject,engine,cfg['native'],check); results.append(row); append_series(journal,row)
                if i in (1,8,16,24,31):
                    print(json.dumps({'completed_historical_BO3':i,'target':31}),flush=True)
        roots=[r for row in results for r in row['roots']]
        target=ATTACK/'HISTORY_RESULTS.json'
        exact=[r for r in roots if r['native']]
        missed=[r for r in exact if r['native'][0]['strict_missed_KO']]
        report={'at':utcnow(),'protocol':phase['protocol'],'source_journal':ref(journal),
            'BO3':len(results),'roots':len(roots),'native_root_statuses':dict(Counter(r['status'] for r in roots)),
            'A_damage_KO_and_prize_agreement':sum(r['baseline_damage_and_KO_matches_replay'] for r in exact),
            'exact_native_pairs':len(exact),'actual_A_factual_KO':sum(r['factual_resolution']['lethal_discard'] for r in roots),
            'strict_missed_native_KO':len(missed),'strict_missed_native_KO_with_baseline_parity':sum(r['baseline_damage_and_KO_matches_replay'] for r in missed),
            'strict_missed_native_KO_all_worlds':sum(len(r['native'])==cfg['native']['historical_worlds'] and
                all(p['strict_missed_KO'] for p in r['native']) for r in missed),
            'BO3_with_exact_strict_missed_KO':sum(any(r['native'] and r['native'][0]['strict_missed_KO'] for r in row['roots']) for row in results),
            'opponent_and_seat_support':dict(Counter((str(row['candidate_seat'])+'/'+row['opponent_id']) for row in results
                if any(r['native'] and r['native'][0]['strict_missed_KO'] for r in row['roots']))),
            'fresh_BO3_opened':0,'CPU_seconds':time.monotonic()-began}
        atomic_json(target,report)
        phase.update(status='history_archived',history=ref(target))
        publish(state,'HISTORY_ARCHIVED','Lock the new source split and the single-action thresholds',began,[journal,target])
        print(json.dumps(report),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','audit')); p.add_argument('--goal-created',type=int)
    args=p.parse_args()
    register(args.goal_created) if args.mode=='register' else audit()
