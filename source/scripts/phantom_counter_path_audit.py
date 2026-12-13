"""Check that the registered counter sequence really executes at every native prompt."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.damage_counter_plan import DamageAllocation,effect_identity
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.damage_counter_mechanics import components,resolve_effect
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref,verify
from scripts.ko_guard_visible_proof import VisibleSeedPrior
from scripts.ko_guard_worker import serial_map
from scripts.panel_response_worker import native_root
from scripts.phantom_followup_worker import summarize
from scripts.prize_followup_audit import STUDY
from scripts.split_ko_public_shadow import public_actor_setup
from scripts.split_ko_trace_analysis import relevant_effect
from scripts.split_ko_trace_worker import ObservedEngine


class ExactCounterAllocation(DamageAllocation):
    """Use the native menu, including nominated targets at zero HP if still legal."""

    def override(self, observation, baseline):
        if not self.program or effect_identity(observation)!=self.key:
            return baseline
        cur=observation['current']
        seat=cur['yourIndex']
        target=self.program.pop(0)
        enemy=cur['players'][1-seat]['bench']
        for index,option in enumerate(observation['select']['option']):
            if option.get('type')!=3 or option.get('playerIndex')!=1-seat or option.get('area')!=5:
                continue
            card=enemy[option['index']]
            if card and card['serial']==target:
                return [index]
        raise ValueError(f'The locked target {target} is missing from the legal damage placement menu')


def record_program(wrapped,inverse):
    choices=[]
    before=wrapped.before
    for event in wrapped.events:
        if not relevant_effect(before,wrapped.before):
            break
        choices.extend(inverse[action['target']['serial']] for action in event['selected'] if action.get('target'))
        before=event['after']
    return choices


def mechanical(case,runtime,engine,prior,check):
    origin,original,actor,token=public_actor_setup(case,runtime,check)
    law=VisibleSeedPrior(prior,case['task']['policy_seed']).proposal(actor.tracker._pf1_belief,origin,actor.deck)
    worlds,seeds=law.bank(None,'short-mechanics-independent',2)
    if seeds!=case['proof']['mechanical_seeds']:
        raise ValueError('The frozen mechanical random stream changed')
    expected=case['proof']['programs']['guarded']
    probes=[]
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root=native_root(engine,origin,token.encode('ascii'),world,seed)
            view=decision_view(root['observation'],origin)
            native=serial_map(origin,view)
            inverse={b:a for a,b in native.items()}
            values={}
            for name,cls in [('original_emitter',DamageAllocation),('strict_emitter',ExactCounterAllocation)]:
                actor_plan=cls(clone(actor),view,engine.cards,[native[s] for s in expected])
                observed=ObservedEngine(engine)
                got=resolve_effect(observed,root,origin,actor_plan.override(view,original),actor_plan,seed)
                values[name]={'program':record_program(observed,inverse),'immediate':summarize(got,inverse)}
            if values['strict_emitter']['program']!=expected or any(
                    values['strict_emitter']['immediate'][k]!=case['proof']['arms']['base'][k] for k in ('KO','prizes','result')):
                raise ValueError('The strict native emission did not preserve the registered counterfactual')
            probes.append(values)
        finally:
            engine.end()
    return {'expected':expected,'probes':probes,'differences':sum(x['original_emitter']['program']!=expected for x in probes)}


def smoke():
    roster=read_json(STUDY/'LABEL_ROSTER.json')
    proto=read_json(verify(roster['protocol']))
    runtime,engine,prior=components(read_json(verify(proto['calibration'])))
    selection={960401,960249,960140,960447}
    for case in roster['cases']:
        if case['task']['id'] in selection:
            print(case['task']['id'],mechanical(case,runtime,engine,prior,lambda:None),flush=True)


def full():
    started=time.monotonic()
    roster_path=STUDY/'LABEL_ROSTER.json'
    roster=read_json(roster_path)
    proto=read_json(verify(roster['protocol']))
    runtime,engine,prior=components(read_json(verify(proto['calibration'])))
    out=STUDY/'COUNTER_PATH_AUDIT.json'
    selected=[]
    for case in roster['cases']:
        seat=case['task']['seat']
        with gzip.open(verify(case['source']),'rt',encoding='utf-8') as handle:
            raw=json.load(handle)
        view=raw['steps'][case['step']][seat]['observation']
        bench=view['current']['players'][1-seat]['bench']
        bounds={c['serial']:(c['hp']+9)//10 for c in bench if c}
        path=case['proof']['programs']['guarded']
        remaining=sum(max(0,count-bounds[serial]) for serial,count in Counter(path).items())
        if remaining:
            selected.append((case,remaining))

    def check():
        if time.monotonic()-started>=1200:
            raise TimeoutError('Mechanical emission audit exceeded its fixed budget')

    checked=[]
    for case,remaining in selected:
        check()
        observed=mechanical(case,runtime,engine,prior,check)
        checked.append({'task':case['task'],'step':case['step'],'remaining_redundant_placements':remaining,**observed})
        if len(checked)%4==0:
            print('finished',len(checked),'of',len(selected),flush=True)
    disagreements=sum(c['differences'] for c in checked)
    atomic_json(out,{'at':utcnow(),'label_roster':ref(roster_path),'runtime':ref(Path(__file__).resolve()),
        'total_label_roots':len(roster['cases']),'roots_with_remaining_redundant_counters':len(checked),
        'public_worlds_checked':2*len(checked),'different_native_sequences':disagreements,
        'seconds':time.monotonic()-started,'checked':checked})
    print(ref(out),disagreements,flush=True)


if __name__=='__main__':
    (full if '--full' in sys.argv else smoke)()
