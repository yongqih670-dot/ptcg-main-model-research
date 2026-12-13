"""Audit the fixed DH6 terminal screen's short-to-long agreement and effective support."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_expansion import collected
from scripts.damage_counter_terminal_control import strata
from scripts.decision_opportunity_review import interval
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.target_selection_audit import STUDY
from scripts.target_selection_intake import source_counts
from scripts.target_selection_precision import effect_label


def analyze(state):
    phase=state['forward_phases']['DH6']
    receipt=read_json(verify(phase['split_label_review']))
    full=collected(phase)
    labels={r['case']['source_trace_sha256']:r for r in receipt['case_metrics']}
    if len(labels)!=len(receipt['case_metrics']):
        raise ValueError('Label source roster contains duplicate BO3')
    summary=Counter()
    by_stratum={}
    population={'factual':[],'compatible':[]}
    for raw in full:
        eligible=raw['eligible_effects']
        tag=strata(raw)
        with gzip.open(verify(raw['source']),'rt',encoding='utf-8') as f:
            episode=json.load(f)
        denominator=source_counts(episode,raw['task'])['by_context'][14]['eligible_initial_effects']
        summary['all_damage_counter_effects']+=denominator
        summary['eligible_for_split_effects']+=eligible
        label=labels.get(raw['source_trace_sha256'])
        group=by_stratum.setdefault(tag,Counter())
        group['all_sources']+=1
        if label:
            group['assayed_sources']+=1
            group[label.get('full_label','unavailable')]+=1
            summary['assayed_complete_terminal_pairs']+=sum(x['complete_worlds'] for x in label.get('metrics',{}).values())
            summary['assayed_terminal_pairs']+=sum(x['n'] for x in label.get('metrics',{}).values())
            batches=[effect_label(b,.025) for b in label.get('independent_batch_metrics',[]) if len(b)==2]
            summary['batch_label_agreement']+=len(batches)==2 and len(set(batches))==1
            summary['directional_batch_agreement']+=len(batches)==2 and batches[0]==batches[1] and batches[0]!='uncertain'
        if not denominator:
            continue
        task=raw['task']
        for name,stats in population.items():
            value=[0.,0.,0.]
            if label:
                weight=label['case']['sampling_weight']
                resolved=label.get('metrics',{}).get(name)
                bounds=resolved['paired_point'] if resolved else [0.,-1.,1.]
                value=[v*eligible/denominator*weight for v in bounds]
            stats.append({'opponent':task['opponent'],'seat':task['seat'],'weight':denominator,'diff':value})
    return {'screen':phase['split_label_review'],'source_count':len(full),'tracking':dict(summary),'stratum':by_stratum,
            'opportunity_weighted_paired_utility':{name:interval(records,('point','censor_lower','censor_upper'),'diff','weight')
                                                 for name,records in population.items()},
            'scope':'One split-eligible representative root per source, selected independent of action scores and final outcome; inverse-probability weighting for sampled same-KO controls and split effects. Denominator includes all nonforced initial damage-counter effects. Conservative bounds include censored scores; unobserved off-policy outcomes remain uncertain. This is a prototype utility estimate, not a BO3 strength estimate.'}


if __name__=='__main__':
    out=STUDY/'SPLIT_KO_TERMINAL_ANALYSIS.json'
    if out.exists():
        raise FileExistsError(out)
    result=analyze(read_json(AUTONOMY/'state.json'))
    atomic_json(out,{'at':utcnow(),'runtime':ref(Path(__file__).resolve()),**result})
    print({k:v for k,v in result.items() if k!='scope'},flush=True)
