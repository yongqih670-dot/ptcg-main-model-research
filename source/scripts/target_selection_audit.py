"""Reopen the raw DH5 source at the two specified native contexts."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.token_features import forced_selection
from scripts.decision_opportunity_scoring import paired_diff
from scripts.hs4_register import AUTONOMY, verify
from scripts.public_action_control import collect
from scripts.public_action_review import local_pass

STUDY = AUTONOMY/'activations/DH6-target-selection-20261204'
CONTEXTS = {7:'TO_HAND',14:'DAMAGE_COUNTER_ANY'}


def action_cards(view, action, metadata):
    state = view['current']
    areas = {2:'hand',3:'discard',4:'active',5:'bench',6:'prize',7:'stadium',12:'looking'}
    resolved = []
    for i in action:
        option = view['select']['option'][i]
        zone = areas.get(option.get('area'))
        owner = option.get('playerIndex')
        entry = None
        if zone and owner in (0,1):
            container = state if zone in ('looking','stadium') else state['players'][owner]
            cards = container.get(zone) or []
            index = option.get('index',-1)
            if 0 <= index < len(cards):
                entry = cards[index]
        resolved.append({'option':i,'area':zone,'owner':owner,'index':option.get('index'),
                         'card':entry['id'] if entry else None,'name':metadata.get(entry['id'],{}).get('name') if entry else None,
                         'serial':entry.get('serial') if entry else None,'hp':entry.get('hp') if entry else None})
    return resolved


def audit(phase):
    plan = read_json(verify(phase['protocol']))
    frozen = read_json(verify(plan['frozen_calibration_protocol']))
    protocol = read_json(verify(frozen['DH1_protocol']))
    metadata = read_json(verify(protocol['card_metadata']))['cards']
    names = {int(row['cardId']):row for row in metadata}
    rows = collect(phase)
    if len(rows)!=384:
        raise ValueError('Original 384-source sample is incomplete')
    by_context = {key:Counter() for key in CONTEXTS}
    opportunities = {key:Counter() for key in CONTEXTS}
    wide = Counter()
    chosen_cards = Counter()
    roots = []
    for row in rows:
        task = row['task']
        seat = task['seat']
        root = row.get('root') or {}
        with gzip.open(verify(row['source']),'rt',encoding='utf-8') as stream:
            episode = json.load(stream)
        steps = episode['steps']
        per_source = Counter()
        for step in steps[:-1]:
            node = step[seat]
            if node['status']!='ACTIVE':
                continue
            obs = node['observation']
            sel = obs.get('select')
            if sel and sel['context'] in CONTEXTS and obs['current']['turn']>0 and not forced_selection(sel):
                per_source[sel['context']]+=1
        for ctx in CONTEXTS:
            opportunities[ctx]['sources_with_eligible_prompt']+=per_source[ctx]>0
            opportunities[ctx]['all_eligible_prompts']+=per_source[ctx]
        if root.get('status')!='scored':
            continue
        step = root['step']
        obs = steps[step][seat]['observation']
        ctx = obs['select']['context']
        if ctx in CONTEXTS:
            by_context[ctx]['representative_scored']+=1
        index = root['nominees']['wide_16']
        if not index:
            continue
        wide['changed']+=1
        first = local_pass(root,'wide_16',plan['gap'],stop=8)
        last = local_pass(root,'wide_16',plan['gap'],start=8)
        wide['halves_disagree']+=first!=last
        gains = {key:paired_diff(bank,root['score_action_indices'].index(index),0) for key,bank in root['scores'].items()}
        midpoint = gains['factual'][0]
        sign = 'positive' if midpoint>0 else 'negative' if midpoint<0 else 'tied'
        both = local_pass(root,'wide_16',plan['gap'])
        same_type = root['families'][0]==root['families'][index]=='card_selection'
        if same_type:
            chosen_cards['changes']+=1
            chosen_cards[sign]+=1
            chosen_cards['passes_both']+=both
        if ctx not in CONTEXTS:
            continue
        by_context[ctx]['changed']+=1
        by_context[ctx][sign]+=1
        by_context[ctx]['passes_both']+=both
        legal_actions = root['actions']
        for action in legal_actions:
            validate_action(obs,action)
        original = steps[step+1][seat]['action']
        if isinstance(original,dict):
            original = original['action']
        if original!=legal_actions[0]:
            raise ValueError('Archived DH1-off action differs from the original replay')
        menu = obs['select']
        roots.append({'task':task,'source':row['source'],'source_trace_sha256':row['source_trace_sha256'],
                      'step':step,'context':ctx,'context_name':CONTEXTS[ctx],'round':obs['current']['round'],
                      'turn':obs['current']['turn'],'remaining_damage_counters':menu['remainDamageCounter'],
                      'selection_bounds':[menu['minCount'],menu['maxCount']],'original':original,
                      'alternate':legal_actions[index],'old_nominee_index':index,
                      'resolved_original':action_cards(obs,original,names),
                      'resolved_alternate':action_cards(obs,legal_actions[index],names),
                      'ordered_menu':action_cards(obs,list(range(len(menu['option']))),names),
                      'old_pair_gains':gains,'old_score_half_pass':[first,last],'old_both_pass':both,
                      'old_score_actions':root['score_action_indices'],'old_score_seeds':root['world_seeds']})
    if dict(wide)!={'changed':155,'halves_disagree':25}:
        raise ValueError(f'Archived wide_16 summary does not reproduce {wide}')
    if dict(chosen_cards)!={'changes':47,'positive':11,'negative':22,'tied':14,'passes_both':8}:
        raise ValueError(f'Archived general card-selection summary does not reproduce {chosen_cards}')
    if [(by_context[k]['changed'],by_context[k]['passes_both']) for k in CONTEXTS]!=[(18,4),(17,4)]:
        raise ValueError('Native context split disagrees with the original records')
    return {'at':utcnow(),'original_study':phase['protocol'],'original_result':phase['review'],
            'original_jobs':[j['result'] for j in phase['runs']],'source_BO3':len(rows),
            'official_engine':frozen['native_windows_official'],'paired_engine':frozen['native_windows_paired'],
            'wide_16':dict(wide),'card_selection':dict(chosen_cards),'native_contexts':by_context,
            'source_opportunity_counts':opportunities,'root_examples':roots}


if __name__=='__main__':
    study = read_json(AUTONOMY/'state.json')['forward_phases']['DH5']
    STUDY.mkdir(exist_ok=True)
    destination = STUDY/'DH5_NATIVE_CONTEXT_AUDIT.json'
    if destination.exists():
        raise FileExistsError(destination)
    result = audit(study)
    atomic_json(destination,result)
    print(json.dumps({key:result[key] for key in ('wide_16','card_selection','native_contexts','source_opportunity_counts')}))
