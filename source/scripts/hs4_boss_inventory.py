"""Pre-register and count factual Boss's Orders opportunities in full BO3s."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs4_boss import BOSS,battle_events,boss_plays,switch_targets
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import AUTONOMY,BASE,OWNER,priority,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle,original_archive

BOSS_DIR = BASE/'boss-20261123'


def register(created):
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state)
        h=state['forward_phases']['HS4']; previous=h['combo']
        if 'boss' in h or previous['status']!='closed_holdout_gate_not_met' or previous['goal']['status']!='complete':
            raise ValueError('Prior combination stage is not fully sealed or Boss already registered')
        contract=read_json(verify(previous['protocol']))
        roster=read_json(verify(contract['source_roster']))
        deck=verify({'path':roster['A']['path']+'/deck.csv','sha256':roster['A']['files']['deck.csv']})
        deck_ids=list(map(int,deck.read_text().split()))
        metadata=read_json(verify(contract['card_metadata']))
        card=next(c for c in metadata['cards'] if c['cardId']==BOSS)
        if len(deck_ids)!=60 or deck_ids.count(BOSS)!=3 or card['cardType']!=3 or 'Orders' not in card['name']:
            raise ValueError('Original signed A deck and catalog do not describe the intended three-copy card')
        src=read_json(verify(previous['source_metrics']))
        old=read_json(verify(previous['holdout_metrics']))
        identities={row['series_id']:row for row in map(json.loads,verify(old['source_journal']).read_bytes().splitlines())}
        slots=read_json(verify(src['slot_manifest']))['subjects']
        by=defaultdict(list)
        for row in slots:
            by[row['opponent_id'],row['candidate_seat']].append(row)
        if len(slots)!=384 or len(by)!=16 or any(len(v)!=24 for v in by.values()):
            raise ValueError('Archived development sampling frame differs')
        rows=[]
        for key, values in sorted(by.items()):
            select=sorted(values,key=lambda r:priority(f'HS4-Boss-dev:2026112381:{r["series_id"]}'))[:12]
            for row in select:
                identity=identities[row['series_id']]
                rows.append({**row,'source_SHA256':identity['source_SHA256'],'public_trajectory_SHA256':identity['public_trajectory_SHA256']})
        archive=original_archive(previous['runs']['source'])
        if BOSS_DIR.exists():
            raise ValueError('Boss activation directory already exists')
        BOSS_DIR.mkdir()
        subjects=BOSS_DIR/'DEVELOPMENT_SOURCES.json'; auth=BOSS_DIR/'AUTHORITY.json'; target=BOSS_DIR/'INVENTORY_PROTOCOL.json'
        atomic_json(subjects,{'at':utcnow(),'archive':archive,'previous_schedule':src['schedule'],'subjects':rows,
            'selection':'12 source slots per opponent/seat by prior hash order. Previously sealed Boss-unopened development only; excluded from any later independent test.'})
        atomic_json(auth,{'at':utcnow(),'thread_id':OWNER,'goal_created':created,'prior_closure':previous['closure'],
            'request':'Run the directly authorized Boss’s Orders timing/target study with frozen A, development first and new independent validation; adjust budget to measured need.'})
        doc={key:contract[key] for key in ('source_roster','card_metadata','repair_protocol','base_diagnostic_protocol','response_model')}
        doc.update(at=utcnow(),authority=ref(auth),development_sources=ref(subjects),deck=ref(deck),
            card={'id':BOSS,'name':card['name'],'count':deck_ids.count(BOSS),'submitted_deck_size':len(deck_ids)},
            pattern='First legal Boss’s Orders Main prompt in every round/turn, with a non-Boss legal option and a visible opposing bench. Actual later Boss timing is observed before the same turn ends, and target requires a confirmed Switch log.',
            windows='Remainder of the active turn, opponent next turn, and A following turn. Prizes and lethal-HP board-to-discard knocks checked on actual replay only.',
            clock_seconds=1200,runtime=[ref(Path(__file__).resolve()),ref(ROOT/'ptcg_lab/hs4_boss.py')])
        atomic_json(target,doc)
        h['boss']={'authority':ref(auth),'protocol':ref(target),'runs':{},'status':'inventory_admitted',
            'baseline_budget_used':dict(state['budget_used']),'goal':{'status':'active','created_unix':created,'thread_id':OWNER}}
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in BOSS_DIR.iterdir())/2**30
        state.update(current_phase='HS4_BOSS_INVENTORY_ADMITTED',next_action='Inventory chronological factual Boss routes on the sealed development group')
        save(state)
        print(json.dumps({'protocol':ref(target),'development_BO3':len(rows),'boss_copies':3}),flush=True)


def factual_routes(replay,aligned,seat):
    frames=replay['steps'][0][0]['visualize']
    choices=defaultdict(list)
    for actor,target in aligned:
        if actor['seat']!=seat:
            continue
        obs=actor['observation']; current=obs['current']; select=obs['select']
        key=(actor['round'],current['turn'])
        plays=boss_plays(obs)
        legal=bool(plays and any(current['players'][1-seat]['bench']) and len(plays)<len(select['option']))
        vi=target['visual_index']
        logs=frames[vi+1].get('logs',[])
        did_play=any(x['type']=='Play' and x['playerIndex']==seat and x.get('cardId')==BOSS for x in logs)
        choices[key].append((actor,target,legal,did_play))
    roots=[]
    for (_,turn), entries in choices.items():
        legal=[(i,a,t) for i,(a,t,flag,_) in enumerate(entries) if flag]
        if not legal:
            continue
        first, actor, target=legal[0]
        played=next(((j,a,t) for j,(a,t,_,did) in enumerate(entries) if j>=first and did),None)
        observed=None
        if played:
            _,_,play_target=played
            i=play_target['visual_index']+1
            if i>=target['terminal_visual_index']:
                raise ValueError('Boss resolved after the game terminal')
            switch_frame=frames[i+1]
            switch=next((log for log in switch_frame.get('logs',[]) if log['type']=='Switch' and log['playerIndex']==1-seat),None)
            if switch is not None:
                observed={'id':switch['cardIdBench'],'serial':switch['serialBench']}
            else:
                raise ValueError('Observed Boss lacks the immediately following opponent Switch log')
        obs=actor['observation']; idx=target['visual_index']; last=target['terminal_visual_index']
        view=replay['steps'][actor['step']][seat]['observation']
        windows=[{k:[0,0] for k in ('knockouts','prize_draws','board_discards','net_prizes')} for _ in range(3)]
        for j in range(idx+1,last+1):
            before, after=frames[j-1],frames[j]
            offset=before['current']['turn']-turn
            if offset>2:
                break
            events=battle_events(before,after,after.get('logs',[]))
            for key,counts in events.items():
                for who in (0,1):
                    windows[offset][key][who] += counts[who]
        roots.append({'step':actor['step'],'round':actor['round'],'turn':turn,'visual_index':idx,'public_sha256':target['public_sha256'],
            'token':bool(view.get('search_begin_input')),'route':'now' if played and played[0]==first else 'later' if played else 'none',
            'target':observed,'play_step':played[1]['step'] if played else None,
            'bench_options':len([x for x in obs['current']['players'][1-seat]['bench'] if x is not None]),
            'legal_calls':len(legal),'windows':windows})
    return roots


def inventory():
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state)
        phase=state['forward_phases']['HS4']['boss']
        if phase['status']!='inventory_admitted':
            raise ValueError('Expected registered development inventory')
        contract=read_json(verify(phase['protocol']))
        for binding in contract['runtime']:
            verify(binding)
        cohort=read_json(verify(contract['development_sources']))
        path=BOSS_DIR/'FACTUAL_BO3.jsonl'
        if path.exists():
            raise ValueError('Existing factual journal is immutable')
        total, route=0,Counter()
        with ZipFile(ROOT/cohort['archive']['path']) as archive:
            for i,subject in enumerate(cohort['subjects'],1):
                if time.monotonic()-started>=contract['clock_seconds']:
                    raise TimeoutError('Development inventory exceeded its fixed CPU window')
                digest,replay=source_episode([archive],subject)
                aligned,_=extract_aligned(replay,digest,native_archive=True)
                if digest!=subject['source_SHA256'] or trajectory_sha(aligned)!=subject['public_trajectory_SHA256']:
                    raise ValueError('Factual inventory differs from sealed original BO3 identity')
                roots=factual_routes(replay,aligned,subject['candidate_seat'])
                total+=bool(roots); route.update(r['route'] for r in roots)
                a_calls=sum(actor['seat']==subject['candidate_seat'] for actor,_ in aligned)
                append_series(path,{**subject,'A_calls':a_calls,'roots':roots})
                if i==1 or i%16==0:
                    print(json.dumps({'complete_BO3':i,'eligible_BO3':total,'turns':sum(route.values())}),flush=True)
        out=BOSS_DIR/'FACTUAL_INVENTORY.json'
        atomic_json(out,{'at':utcnow(),'inventory_protocol':phase['protocol'],'source_journal':ref(path),
            'BO3':len(cohort['subjects']),'eligible_BO3':total,'first_prompt_routes':dict(route),
            'counted_CPU_seconds':time.monotonic()-started,'counterfactual_comparisons':0,'fresh_holdout_opened':0})
        phase.update(status='inventory_archived',inventory=ref(out))
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(path.stat().st_size+out.stat().st_size)/2**30
        state.update(current_phase='HS4_BOSS_INVENTORY_ARCHIVED',next_action='Freeze matched Boss timing and target simulation')
        save(state)
        print(json.dumps(read_json(out)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','inventory'))
    p.add_argument('--goal-created',type=int)
    args=p.parse_args()
    register(args.goal_created) if args.mode=='register' else inventory()
