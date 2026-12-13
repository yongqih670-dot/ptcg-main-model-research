"""Compare the one response repair to both frozen parents on identical worlds."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_report import conditional_weights
from scripts.hs4_attack_follow_report import paired_boot,read_rows
from scripts.hs4_prize_reply_control import STUDY,load,publish
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK


def compare(rows,census,roster,statistics):
    judges=('old','rule')
    evidence=[]; by_outcome={'positive':[],'negative':[]}; used=Counter(); seats=Counter(); opponents=Counter()
    for row in rows:
        measures=defaultdict(list); access=False; fact=row['factual_prizes']>0
        for pair in row['pair']:
            corrected=pair['candidate'].get('responders',{})
            if (not all(j in corrected and corrected[j]['status']=='complete' for j in judges)
                    or any(pair['previous'][j] is None for j in judges)):
                continue
            for j in judges:
                stats=corrected[j]['candidate_changes']
                access=access or bool(stats.get('legal_attack_executed',0))
                used.update({f'{j}/{label}':count for label,count in stats.items()})
                original=int(pair['previous'][j]>0); new=int(corrected[j]['prizes']>0)
                measures[j+'/original'].append(original)
                measures[j+'/candidate'].append(new)
                measures[j+'/gain'].append(new-original)
                measures['mean/original'].append(original)
                measures['mean/candidate'].append(new)
                measures['mean/gain'].append(new-original)
                if stats.get('legal_attack_executed',0):
                    measures[j+'/legal_intervention_prize'].append(new)
        if access:
            seats[row['candidate_seat']]+=1; opponents[row['opponent_id']]+=1
        measures['factual']=[int(fact)]
        for name in (*judges,'mean'):
            for arm in ('original','candidate'):
                predictions=measures[name+'/'+arm]
                if predictions:
                    p=sum(predictions)/len(predictions)
                    measures[name+'/'+arm+'_bias']=[p-fact]
                    measures[name+'/'+arm+'_Brier']=[(p-fact)**2]
        evidence.append((row,measures)); by_outcome['positive' if fact else 'negative'].append((row,measures))
    metrics=sorted({key for _,m in evidence for key in m})
    def score(sub):
        return paired_boot(sub,conditional_weights(census,[r for r,_ in sub],roster),metrics,statistics)
    return {'all':score(evidence),'by_factual_outcome':{name:score(sub) for name,sub in by_outcome.items()},
            'execution':dict(used),'changed_source_BO3':sum(seats.values()),'changed_by_seat':dict(seats),
            'changed_by_opponent':dict(opponents)}


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='component_archived':
            raise ValueError('Expected the sealed same-world component result')
        cfg=read_json(verify(phase['protocol'])); cont=read_json(verify(cfg['continuity_protocol']))
        roster=read_json(verify(cont['source_roster'])); c=read_rows(cfg['previous_census'])
        registry=read_json(verify(phase['component_metrics'])); rows=read_rows(registry['journal'])
        if len(rows)!=cfg['slots'] or [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in c if r['selected']]:
            raise ValueError('Component result changes the preregistered whole-source scope')
        result=compare(rows,c,roster,cfg['bootstrap']); spec=read_json(verify(phase['component_protocol'])); gate=spec['admission']
        estimates=result['all']; scope=result['changed_by_seat']
        checks={'legal_route_coverage':result['changed_source_BO3']>=gate['minimum_patch_sources'] and
                    all(scope.get(i,0)>=gate['minimum_patch_seats'] for i in (0,1)) and
                    len(result['changed_by_opponent'])>=gate['minimum_patch_opponents'],
                'mixed_prediction_increase':estimates['mean/gain']['point']>=gate['minimum_mixed_prediction_increase'],
                'point_gain_not_negative_in_either':all(estimates[j+'/gain']['point']>=gate['minimum_nonnegative_each_responder_point_gain']
                    for j in ('old','rule'))}
        destination=STUDY/'COMPONENT_DEVELOPMENT.json'
        atomic_json(destination,{'at':utcnow(),'component':phase['component_protocol'],'component_run':phase['component_metrics'],
            'report_runtime':ref(Path(__file__)),'development_BO3':len(rows),**result,'mechanical_admission_checks':checks,
            'admitted_to_independent_preparation':all(checks.values()),'fresh_independent_BO3':0})
        phase.update(status='independent_preparation' if all(checks.values()) else 'mechanical_repair_failed',
                     component_development=ref(destination))
        publish(state,phase['status'],'Apply the frozen mechanical coverage and effect requirements',start,(destination,))
        print(json.dumps({'result':phase['component_development'],'changed':result['changed_source_BO3'],
            'paired_mixed_gain':estimates['mean/gain'],'gates':checks}),flush=True)


if __name__=='__main__':
    main()
