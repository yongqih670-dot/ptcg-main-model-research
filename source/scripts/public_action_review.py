"""Freeze the DH5 public-only training admission decision."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.decision_opportunity_review import interval
from scripts.decision_opportunity_scoring import paired_diff
from scripts.public_action_worker import ARMS

FIELDS = ('gain','conservative_lower','conservative_upper')


def local_pass(root, arm, gap, start=0, stop=None):
    nominee = root['nominees'][arm]
    if not nominee or len(root['scores']) != 2:
        return False
    i = root['score_action_indices'].index(nominee)
    return all(paired_diff(bank[start:stop],i,0)[1] >= gap for bank in root['scores'].values())


def factual_gains(root, changed, baseline, world_limit=None):
    if changed == baseline:
        return [0.,0.,0.]
    indices = root['score_action_indices']
    return paired_diff(root['scores']['factual'][:world_limit],indices.index(changed),indices.index(baseline))


def estimate(rows):
    changes = [row for row in rows if row['changed']]
    return {'all_eligible':interval(rows,FIELDS,'diff','weight'),
            'actual_changes':interval(changes,FIELDS,'diff'),
            'source_changes':len(changes)}


def effect_gates(effect,gates):
    total,actual = effect['all_eligible'],effect['actual_changes']
    return {
        'all_eligible':bool(total and total['point']['gain']>=gates['minimum_positive_chooser_increment_all_eligible']
                            and total['censoring_inclusive_95'][0]>0),
        'actual_changes':bool(actual and actual['point']['gain']>=gates['minimum_gain_when_actually_changed']
                              and actual['censoring_inclusive_95'][0]>0),
    }


def review(rows, plan):
    gap = plan['gap']
    gates = plan['opportunity_admission']
    primary = plan['primary_arm']
    availability = Counter()
    counts = {arm:Counter() for arm in ARMS}
    stats = defaultdict(list)
    reliable = defaultdict(list)
    families = defaultdict(list)
    transitions = Counter()
    unknown = Counter()
    contrasts = {'candidate_coverage_8':('wide_8','legacy_8'),
                 'candidate_coverage_16':('wide_16','legacy_16'),
                 'selection_precision_old':('legacy_16','legacy_8'),
                 'selection_precision_wide':('wide_16','wide_8')}
    for row in rows:
        root = row.get('root') or {}
        available = root.get('status') == 'scored'
        availability['representative_scored'] += available
        if not available:
            unknown[root.get('reason','no_eligible_prompt')] += 1
        picks = root['nominees'] if available else dict.fromkeys(ARMS,0)
        slot = {'seat':row['task']['seat'],'opponent':row['task']['opponent'],'weight':row['eligible_prompts']}
        if not slot['weight']:
            continue
        if available:
            availability['expanded_on_this_source'] += len(root['actions']) > root['old_candidates']
            availability['enumerated_public_candidates'] += root['enumerated_candidates']
            availability['legacy_candidates'] += root['old_candidates']
            availability['expanded_candidates'] += len(root['actions'])
            availability['distinct_hand_supported'] += root['has_compatible_hand']
            paired_entries = [entry for bank in root['scores'].values() for world in bank for entry in world]
            availability['independent_terminal_planned'] += len(paired_entries)
            availability['independent_terminal_complete'] += sum(e[0] is not None for e in paired_entries)
            availability['nominated_only_from_expansion'] += picks[primary]>=root['old_candidates']
        for arm,pick in picks.items():
            diff = factual_gains(root,pick,0)
            stats[arm].append({**slot,'changed':pick!=0,'diff':diff})
            c = counts[arm]
            c['changed'] += pick!=0
            if not pick:
                continue
            c['factual_positive'] += diff[0]>0
            c['factual_negative'] += diff[0]<0
            c['factual_tied'] += diff[0]==0
            c['factual_robust'] += diff[1]>=gap
            before = local_pass(root,arm,gap,stop=8)
            later = local_pass(root,arm,gap,start=8)
            full = local_pass(root,arm,gap)
            c['robust_first_half'] += before
            c['robust_second_half'] += later
            c['robust_full'] += full
            c['same_nominee_changes_local_verdict_with_scoring_precision'] += before!=full
            c['same_nominee_halves_disagree'] += before!=later
            c['factual_robust_only'] += diff[1]>=gap and not full
            if arm == primary:
                family = root['families'][0]+' => '+root['families'][pick]
                families[family].append((len(stats[arm])-1,full))
                transitions[family] += 1
                if full:
                    reliable[family].append(slot)
                    c['robust_from_candidate_expansion'] += pick>=root['old_candidates']
        for name,(new,old) in contrasts.items():
            stats[name].append({**slot,'changed':picks[new]!=picks[old],
                                'diff':factual_gains(root,picks[new],picks[old])})
    total = len(rows)
    terminals = availability['independent_terminal_planned']
    technical = {'representative':availability['representative_scored']/total>=gates['minimum_representative_scored_coverage'],
                 'terminal':bool(terminals and availability['independent_terminal_complete']/terminals>=gates['minimum_terminal_label_coverage'])}
    effects = {arm:estimate(records) for arm,records in stats.items()}
    primary_gain = effect_gates(effects[primary],gates)
    considered = []
    for family, family_rows in families.items():
        support = reliable[family]
        support_gates = {
            'sources':len(support)>=gates['minimum_robust_category_sources'],
            'opponents':len({r['opponent'] for r in support})>=gates['minimum_opponents'],
            'each_seat':all(sum(r['seat']==s for r in support)>=gates['minimum_each_seat'] for s in (0,1)),
        }
        candidates = {idx for idx,_ in family_rows}
        records = [row if idx in candidates else {**row,'changed':False,'diff':[0.,0.,0.]}
                   for idx,row in enumerate(stats[primary])]
        family_gain = estimate(records) if all(support_gates.values()) else None
        gain_gates = effect_gates(family_gain,gates) if family_gain else None
        considered.append({'family':family,'robust_sources':len(support),'nominees':len(candidates),
                           'coverage_gates':support_gates,'effect':family_gain,'effect_gates':gain_gates})
    qualified = [r for r in considered if r['effect_gates'] and all(r['effect_gates'].values())]
    qualified.sort(key=lambda r:(-r['effect']['all_eligible']['point']['gain'],r['family']))
    chosen = qualified[0]['family'] if qualified and all(technical.values()) and all(primary_gain.values()) else None
    return {'source_BO3':total,'eligible_prompts':sum(r['eligible_prompts'] for r in rows),
            'primary_arm':primary,'availability':dict(availability),'unavailable_reasons':dict(unknown),
            'nominee_counts':{arm:dict(c) for arm,c in counts.items()},
            'effects':effects,'technical_gates':technical,'primary_gain_gates':primary_gain,
            'family_candidates':sorted(considered,key=lambda row:(-row['robust_sources'],-row['nominees'],row['family'])),
            'selected_correction_family':chosen}
