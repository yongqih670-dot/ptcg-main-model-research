"""Audit main-phase transitions and the Pad-versus-Mind-Bend opportunity."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.pad_mind_bend import alternative, competition, MIND_BEND
from scripts.damage_counter_expansion import collected
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.public_action_control import collect
from scripts.public_action_review import factual_gains, local_pass

STUDY = AUTONOMY/'activations/DH7-main-action-20261204'


def actions(step, seat):
    value = step[seat]['action']
    return value['action'] if isinstance(value, dict) else value


def baseline_followthrough(steps, root, seat, origin):
    end = len(steps)-1
    resolved = []
    for i in range(root, end):
        item = steps[i][seat]
        view = item.get('observation') or {}
        cur,menu = view.get('current'),view.get('select')
        if not cur or (cur['round'],cur['turn']) != (origin['round'],origin['turn']):
            break
        if item['status'] != 'ACTIVE' or not menu:
            continue
        selected = actions(steps[i+1],seat)
        resolved.extend(menu['option'][k] for k in selected)
    return {'later_attack_ids':[z['attackId'] for z in resolved[1:] if z['type'] == 13],
            'observed_actions_in_own_turn':len(resolved),
            'same_attack_observed':any(z.get('attackId')==MIND_BEND for z in resolved[1:])}


def audit_series(row, episode):
    seat = row['task']['seat']
    steps = episode['steps']
    frequency = Counter()
    roots = []
    competitive = 0
    for step,frame in enumerate(steps[:-1]):
        item = frame[seat]
        view = item.get('observation') or {}
        menu = view.get('select')
        if item['status'] != 'ACTIVE' or not menu or len(menu['option']) < 2 or menu['context'] in (7,14):
            continue
        frequency[str(menu['context'])] += 1
        rivals = competition(view)
        if rivals is None:
            continue
        competitive += 1
        base = actions(steps[step+1],seat)
        if len(base)!=1 or base[0] not in rivals[0]:
            continue
        cur = view['current']
        roots.append({'step':step,'round':cur['round'],'turn':cur['turn'],
                      'base':base,'alternative':[rivals[1]],'token':bool(view.get('search_begin_input')),
                      **baseline_followthrough(steps,step,seat,cur)})
    return {'task':row['task'],'source':row['source'],'source_trace_sha256':row['source_trace_sha256'],
            'nonforced_other_contexts':dict(frequency),'competing_pad_or_attack':competitive,'eligible':len(roots),'roots':roots}


def discover():
    started = time.monotonic()
    s = read_json(AUTONOMY/'state.json')
    d5,d6 = (s['forward_phases'][k] for k in ('DH5','DH6'))
    data = {'DH5':collect(d5),'DH6_expansion':collected(d6)}
    if [len(r) for r in data.values()] != [384,384]:
        raise ValueError('Discovery requires both complete 384-BO3 historical cohorts')
    rows = []
    transitions = defaultdict(Counter)
    anchors = []
    pools = {}
    for name, series in data.items():
        local = []
        for row in series:
            with gzip.open(verify(row['source']),'rt',encoding='utf-8') as stream:
                native = json.load(stream)
            item = audit_series(row,native)
            rows.append({'cohort':name,**item})
            local.append(item)
            root = row.get('root') or {}
            index = root.get('nominees',{}).get('wide_16',0)
            if name!='DH5' or not index:
                continue
            seat = row['task']['seat']
            view = native['steps'][root['step']][seat]['observation']
            ctx = view['select']['context']
            if ctx in (7,14):
                continue
            tag = f"{ctx}:{root['families'][0]} => {root['families'][index]}"
            gain = factual_gains(root,index,0)[0]
            both = local_pass(root,'wide_16',.025)
            transitions[tag].update({'changed':1,'factual_positive':gain>0,'factual_negative':gain<0,
                                     'robust_two_hand_development':both})
            if root['actions'][index]==alternative(view,root['actions'][0]):
                anchors.append({'task':row['task'],'source':row['source'],'root':root['step'],'factual_gain':gain,
                                'both_pass':both,**baseline_followthrough(native['steps'],root['step'],seat,view['current'])})
        frequency=Counter()
        for r in local:
            frequency.update(r['nonforced_other_contexts'])
        pools[name]={'sources':len(local),'eligible_BO3':sum(r['eligible']>0 for r in local),
                    'eligible_decisions':sum(r['eligible'] for r in local),'other_contexts':dict(frequency),
                    'opponents_covered':len({r['task']['opponent'] for r in local if r['eligible']}),
                    'both_seats':sorted({r['task']['seat'] for r in local if r['eligible']}),
                    'later_same_attack':sum(x['same_attack_observed'] for r in local for x in r['roots'])}
    if len({r['source_trace_sha256'] for r in rows})!=len(rows):
        raise ValueError('Old discovery cohorts are not disjoint')
    STUDY.mkdir(exist_ok=True)
    output = STUDY/'PUBLIC_MAIN_DISCOVERY.json'
    if output.exists():
        raise FileExistsError(output)
    atomic_json(output,{'at':utcnow(),'scope':'Development evidence only. Raw source BO3 and all derived worlds are excluded from fresh evaluation.',
                        'DH5':d5['review'],'DH6':d6['expansion_review'],'pools':pools,'transitions':transitions,
                        'pad_mind_bend_previous_score_anchors':anchors,'public_opportunity_rows':rows,
                        'elapsed_seconds':time.monotonic()-started})
    print(ref(output),pools,anchors,flush=True)


if __name__ == '__main__':
    discover()
