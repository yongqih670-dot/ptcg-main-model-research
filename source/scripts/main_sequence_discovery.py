"""Count legal evolution and draw-order deviations in existing full BO3."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.main_action_control import load_records
from scripts.main_action_discovery import STUDY, actions

DRAKLOAK=120
DRAGAPULT=121
PHANTOM_DIVE=154


def pokemon(board,area,index):
    slots=board['active'] if area==4 else board['bench'] if area==5 else []
    return slots[index] if isinstance(index,int) and 0<=index<len(slots) else None


def available(observation, action):
    menu=observation['select']
    cur=observation['current']
    if menu['context']!=0 or len(action)!=1:
        return None,None
    options=menu['option']
    old=options[action[0]]
    own=cur['players'][cur['yourIndex']]
    hand=own['hand']
    if old['type']==9 and own['deckCount']>=3 and hand[old['index']]['id']==DRAGAPULT:
        area,index=old['inPlayArea'],old['inPlayIndex']
        target=pokemon(own,area,index)
        if target and target['id']==DRAKLOAK:
            draw=next((i for i,item in enumerate(options)
                       if item['type']==10 and item.get('area')==area and item.get('index')==index),None)
            if draw is not None:
                return ('draw_before_evolving_source',{'index':draw,'serial':target['serial']}),None
    active=pokemon(own,4,0)
    enemy=pokemon(cur['players'][1-cur['yourIndex']],4,0)
    if old['type'] in (7,10) and active and active['id']==DRAKLOAK and enemy and 70<enemy['hp']<=200 and 2 in active['energies'] and 5 in active['energies']:
        evol=next((i for i,item in enumerate(options) if item['type']==9 and item.get('inPlayArea')==4
                   and item.get('inPlayIndex')==0 and hand[item['index']]['id']==DRAGAPULT),None)
        if evol is not None:
            return None,('capable_active_evolution_first',{'index':evol,'serial':active['serial']})
    return None,None


def own_turn_after(steps,index,seat,origin):
    for i in range(index+1,len(steps)-1):
        item=steps[i][seat]
        obs=item.get('observation') or {}
        current=obs.get('current')
        if not current or (current['round'],current['turn'])!=(origin['round'],origin['turn']):
            return
        if item['status']!='ACTIVE' or not obs.get('select'):
            continue
        selected=actions(steps[i+1],seat)
        for j in selected:
            yield obs,obs['select']['option'][j]


def scan(source):
    task=source['task']
    seat=task['seat']
    with gzip.open(verify(source['source']),'rt',encoding='utf-8') as f:
        episode=json.load(f)
    roots=[]
    for step,frame in enumerate(episode['steps'][:-1]):
        node=frame[seat]
        obs=node.get('observation') or {}
        if node['status']!='ACTIVE' or not obs.get('select') or obs['select']['context']!=0:
            continue
        old=actions(episode['steps'][step+1],seat)
        for possible in available(obs,old):
            if possible is None:
                continue
            name,new=possible
            afterward=own_turn_after(episode['steps'],step,seat,obs['current'])
            native_attack=any(op.get('attackId')==PHANTOM_DIVE for _,op in afterward) if name=='capable_active_evolution_first' else None
            roots.append({'family':name,'step':step,'round':obs['current']['round'],'turn':obs['current']['turn'],
                          'baseline':old,'proposed':[new['index']],'serial':new['serial'],
                          'native_token':bool(obs.get('search_begin_input')),'baseline_later_phantom_dive':native_attack})
    return {'task':task,'source':source['source'],'source_trace_sha256':source['source_trace_sha256'],'roots':roots}


def run():
    started=time.monotonic()
    state=read_json(AUTONOMY/'state.json')
    phase=state['forward_phases']['DH7']
    assess=read_json(verify(phase['development']))
    if assess['one_component_admitted']:
        raise ValueError('An admitted main-action component still takes priority')
    sources=load_records(phase,'source')
    rows=[scan(r) for r in sources]
    exposure=Counter();roots=Counter();later=Counter()
    for r in rows:
        exposure.update({q['family'] for q in r['roots']})
        roots.update(q['family'] for q in r['roots'])
        later.update(q['family'] for q in r['roots'] if q['baseline_later_phantom_dive'])
    result=STUDY/'SECONDARY_SEQUENCE_DISCOVERY.json'
    if result.exists():
        raise FileExistsError(result)
    atomic_json(result,{'at':utcnow(),'parent_result':phase['development'],'source_census':phase['binding'],
        'scope':'Development-only public observation. These evolution/ability contexts were not scored in the Pad experiment. No training or independent validation credit.',
        'routine':'Check availability of an immediately forfeited draw from the same Drakloak, or an immediately legal active evolution that could use already attached energies for Phantom Dive. Count source exposure and factual followthrough; base damage is a public filter, not a KO proof.',
        'source_count':len(rows),'distinct_bo3':dict(exposure),'root_count':dict(roots),'factual_later_phantom_dive':dict(later),
        'elapsed_seconds':time.monotonic()-started,'rows':rows})
    print(ref(result),dict(exposure),dict(roots),dict(later),flush=True)


if __name__=='__main__':
    run()
