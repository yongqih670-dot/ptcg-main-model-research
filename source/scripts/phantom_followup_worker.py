"""Native proof, independent source census, and terminal labels for one public cue."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.damage_counter_plan import DamageAllocation
from ptcg_lab.direct_hand_agent import DirectHandAgent
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.phantom_followup_counters import extra_counter_plan,phantom_prompt,recorded_allocations
from scripts.damage_counter_mechanics import components,resolve_effect
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref,verify
from scripts.ko_guard_terminal import score
from scripts.ko_guard_visible_proof import VisibleSeedPrior
from scripts.ko_guard_worker import serial_map,short_proof
from scripts.panel_response_worker import live_source,native_root,source_context
from scripts.split_ko_public_shadow import public_actor_setup
from scripts.split_ko_trace_analysis import relevant_effect
from scripts.split_ko_trace_worker import ObservedEngine


def summarize(outcome, inverse):
    if outcome['pending_boundary']=='step_cap':
        raise ValueError('Incomplete allocation mechanics')
    return {'KO':sorted(inverse[s] for s in outcome['knocked_out_targets']),
            'prizes':outcome['prizes_taken'],'result':outcome['terminal'],'steps':len(outcome['path'])}


def forward_proof(case, origin, original, actor, token, engine, prior, check):
    if not token or not phantom_prompt(origin):
        return {'status':'unavailable','reason':'missing_native_prompt'}
    seat=case['task']['seat']
    safe_prior=VisibleSeedPrior(prior,case['task']['policy_seed'])
    law=safe_prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
    if law is None:
        return {'status':'unavailable','reason':'public_inventory'}
    worlds,seeds=law.bank(None,'short-mechanics-independent',2)
    branches=[]
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root=native_root(engine,origin,token.encode('ascii'),world,seed)
            view=decision_view(root['observation'],origin)
            native=serial_map(origin,view)
            inverse={b:a for a,b in native.items()}
            recorder=ObservedEngine(engine)
            initial=resolve_effect(recorder,root,origin,original,clone(actor),seed)
            base=summarize(initial,inverse)
            sequence=[]
            before=recorder.before
            for event in recorder.events:
                if not relevant_effect(before,recorder.before):
                    break
                sequence.extend(inverse[action['target']['serial']] for action in event['selected'] if action.get('target'))
                before=event['after']
            proposal=extra_counter_plan(origin,engine.cards,sequence) if base['result']<0 else None
            if proposal is None:
                branches.append({'status':'unchanged','arms':{'base':base},'original_program':sequence})
                continue
            alt=DamageAllocation(clone(actor),view,engine.cards,[native[s] for s in proposal['program']])
            first=alt.override(view,original)
            after=short_proof(engine,root,origin,first,alt,seed,inverse)
            if not all(after[k]==base[k] for k in ('KO','prizes','result')):
                branches.append({'status':'unchanged','arms':{'base':base},'original_program':sequence,
                                 'reason':'immediate_outcome_changed'})
                continue
            branches.append({'status':'changed','original_program':sequence,'proposal':proposal,
                             'arms':{'base':base,'guarded':after},'programs':{'guarded':proposal['program']}})
        except (KeyError,ValueError) as exc:
            return {'status':'unavailable','reason':str(exc)}
        finally:
            engine.end()
    if branches[0]!=branches[1]:
        return {'status':'unavailable','reason':'mechanical_public_worlds_disagree'}
    return {**branches[0],'mechanical_seeds':seeds}


def live_census(source,episode,runtime,engine,prior,check):
    seat=source['task']['seat']
    roots=list(recorded_allocations(episode,seat,engine.cards))
    if not roots:
        return []
    pending={root['step'] for root in roots}
    aligned,_,steps,frames,_=source_context(episode,source['source']['sha256'])
    actor=DirectHandAgent(runtime,seat,source['task'])
    values=[]
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        check()
        origin=row['observation']
        selected=actor.choose(origin)
        if selected!=frames[target['visual_index']+1]['selected']:
            raise ValueError('The frozen complete-source acting prefix changed')
        if row['step'] in pending:
            i=row['step']
            token=steps[i][seat]['observation'].get('search_begin_input')
            case={**source,'step':i}
            audit=forward_proof(case,origin,selected,actor,token,engine,prior,check)
            values.append({'step':i,**audit})
            pending.remove(i)
            if not pending:
                break
    if pending:
        raise ValueError('The full source archive did not reconstruct every designated root')
    return values


def worker(cfg_path):
    from ptcg_lab.evaluate import load_official

    cfg=read_json(cfg_path)
    protocol=read_json(verify(cfg['protocol']))
    calibration=read_json(verify(protocol['calibration']))
    binding=read_json(verify(protocol['panel']))
    for f in protocol['runtime']:
        verify(f)
    for f in read_json(verify(calibration['native_windows_official']))['files'].values():
        verify(f)
    runtime,engine,prior=components(calibration)
    directory=cfg_path.parent
    started=time.monotonic()

    def check():
        if time.time()>cfg['deadline']-30:
            raise TimeoutError('Owned Phantom Dive job reached its time limit')

    if cfg['mode']=='survey':
        official=load_official(directory)
        seen=set(protocol['excluded_full_BO3'])|set(cfg['already_seen'])
        for i,task in enumerate(cfg['tasks'],1):
            check()
            specimen=live_source(directory,task,binding,runtime,official)
            digest=specimen['source_trace_sha256']
            if digest in seen:
                raise ValueError('Repeated old or new official full BO3 trajectory')
            seen.add(digest)
            with gzip.open(verify(specimen['source']),'rt',encoding='utf-8') as stream:
                episode=json.load(stream)
            observed=live_census(specimen,episode,runtime,engine,prior,check)
            append_series(directory/'JOURNAL.jsonl',{**specimen,'roots':observed})
            atomic_json(directory/'PROGRESS.json',{'mode':'survey','completed':i,'expected':len(cfg['tasks'])})
    else:
        label=read_json(verify(cfg['label_roster']))
        roster={(c['task']['id'],c['step']):c for c in label['cases']}
        for i,case in enumerate(cfg['cases'],1):
            check()
            if case!=roster[case['task']['id'],case['step']]:
                raise ValueError('Worker ROI differs from the pre-score sample')
            file=directory/f"BANKS_{case['task']['id']}_{case['step']}.jsonl"
            finished=score(case,runtime,engine,prior,binding,protocol['worlds_per_bank'],check,lambda b:append_series(file,b))
            append_series(directory/'JOURNAL.jsonl',{'case':case,'banks':ref(file),'scores':finished})
            atomic_json(directory/'PROGRESS.json',{'mode':'score','completed':i,'expected':len(cfg['cases'])})
    atomic_json(directory/'RESULT.json',{'journal':ref(directory/'JOURNAL.jsonl'),'seconds':time.monotonic()-started})


def fixtures():
    from scripts.prize_followup_audit import STUDY
    scan=read_json(STUDY/'OLD_OPPORTUNITY_CENSUS.json')
    samples=sorted(scan['sources_with_opportunity'],key=lambda r:r['task']['id'])[:3]
    from scripts.hs4_register import AUTONOMY
    state=read_json(AUTONOMY/'state.json')
    parent=read_json(verify(state['forward_phases']['DH6_KO_FOLLOWUP']['fresh_protocol']))
    runtime,engine,prior=components(read_json(verify(parent['calibration'])))
    receipt=[]
    for src in samples:
        case={**{k:src[k] for k in ('task','source','source_trace_sha256')},'step':src['cases'][0]['step']}
        origin,action,actor,token=public_actor_setup(case,runtime,lambda:None)
        result=forward_proof(case,origin,action,actor,token,engine,prior,lambda:None)
        receipt.append({'task':case['task'],'step':case['step'],'projected_from_old_record':src['cases'][0],'native':result})
    if not samples or not any(r['native']['status']=='changed' for r in receipt):
        raise ValueError(f'No native technical witness of the proposed adjustment: {receipt}')
    p=STUDY/'NATIVE_FIXTURES.json'
    atomic_json(p,{'at':utcnow(),'old_geometry_census':ref(STUDY/'OLD_OPPORTUNITY_CENSUS.json'),'runtime':ref(Path(__file__).resolve()),'cases':receipt})
    print(ref(p),[(r['task']['id'],r['native']['status']) for r in receipt],flush=True)


if __name__=='__main__':
    if sys.argv[1]=='fixture':
        fixtures()
    else:
        worker(Path(sys.argv[1]).resolve())
