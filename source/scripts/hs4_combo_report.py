"""Whole-BO3 paired inference, censoring bounds and the frozen factorial gate."""
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_combo_control import COMBO,LOCK,idle,journal,original_archive
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_report import duplicate_filter
from scripts.hs4_run_local import save

ARMS = ('A','old','response','value','combo')
COMPARISONS = {'combo-'+arm:{'combo':1,arm:-1} for arm in ARMS[:-1]}
COMPARISONS.update({arm+'-A':{arm:1,'A':-1} for arm in ('old','response','value')})
COMPARISONS['interaction'] = {'combo':1,'response':-1,'value':-1,'old':1}
SCORES = {**COMPARISONS,**{'level-'+arm:{arm:1} for arm in ARMS}}


def contrast(choices, bank, coefficients, n):
    """The same action cancels before expanding possible unfinished outcomes."""
    action_coefs = Counter()
    for arm, coef in coefficients.items():
        action_coefs[choices[arm]] += coef
    actions = [(a,c) for a,c in action_coefs.items() if c]
    if not actions:
        return np.array([0.,0.,0.,n,n,0.,0.])
    lower = upper = exact = paired = 0.
    for w in range(n):
        actual = missing_low = missing_high = 0.
        for action, coef in actions:
            values = bank.get(str(action))
            y = values[w] if values is not None else None
            if y is None:
                missing_low += min(0,coef)
                missing_high += max(0,coef)
            else:
                actual += y*coef
        lower += actual+missing_low
        upper += actual+missing_high
        if missing_low==missing_high:
            exact += actual
            paired += 1
    return np.array([lower,upper,exact,paired,n,paired,n])


def summarize(row,n):
    out = defaultdict(lambda:np.zeros(7))
    out['trigger/call'][:2] = [row['opportunities'],row['A_calls']]
    out['trigger/source_BO3'][:2] = [bool(row['opportunities']),1.]
    for root in row['roots']:
        weight, choices = root['weight'], root['choices']
        flags = root['selector_status']
        out['selector/joint'][:2] += weight*np.array([all(v=='complete' for v in flags.values()),1.])
        for arm in ARMS[1:]:
            out['selector/'+arm][:2] += weight*np.array([flags[arm]=='complete',1.])
            changed = choices[arm]!=choices['A']
            out['change_given_eligible/'+arm][:2] += weight*np.array([changed,1.])
            out['change_per_A_call/'+arm][0] += weight*changed
        for bank in ('current_hand','public'):
            for name, coeff in SCORES.items():
                for judge in ('old','new'):
                    key = bank+'/'+judge
                    vector = weight*contrast(choices,root['banks'].get(key,{}),coeff,n)
                    out[key+'/'+name] += vector
                    out[bank+'/mix/'+name] += vector*.5
    for arm in ARMS[1:]:
        out['change_per_A_call/'+arm][1] += row['A_calls']
    return out


def estimate(rows,weights,cfg,n):
    matrix = [summarize(row,n) for row in rows]
    tags = sorted(set().union(*matrix))
    packed = np.asarray([[row.get(tag,np.zeros(7)) for tag in tags] for row in matrix])
    strata = defaultdict(list)
    for i,row in enumerate(rows):
        strata[row['opponent_id'],row['candidate_seat']].append(i)
    total = np.zeros((len(tags),7))
    replicates = cfg['bootstrap_replicates']
    samples = np.zeros((replicates,len(tags),7))
    rng = np.random.default_rng(cfg['paired_bootstrap_seed'])
    for (opponent,_),indices in sorted(strata.items()):
        size = len(indices)
        weight = weights[opponent]/(2*size)
        values = packed[indices].reshape(size,-1)
        total += weight*values.sum(axis=0).reshape(len(tags),7)
        draw = rng.multinomial(size,[1/size]*size,size=replicates)
        samples += weight*(draw@values).reshape(replicates,len(tags),7)

    def metric(p,s):
        finite = s[np.isfinite(s)]
        return {'mean':float(p),'CI95':np.quantile(finite,[.025,.975]).tolist()} if np.isfinite(p) and len(finite) else None

    report = {}
    with np.errstate(divide='ignore',invalid='ignore'):
        for i,tag in enumerate(tags):
            p,s = total[i],samples[:,i].T
            def ratio(a,b):
                return metric(p[a]/p[b],s[a]/s[b])
            if tag.startswith(('trigger/','selector/','change_')):
                report[tag] = ratio(0,1)
            else:
                low,high = ratio(0,4),ratio(1,4)
                report[tag] = {'effect_complete':ratio(2,3),'joint_CI95':[low['CI95'][0],high['CI95'][1]] if low and high else None,
                               'point_censoring_bounds':[low['mean'],high['mean']] if low and high else None,
                               'coverage_on_different_action':ratio(5,6),'different_action_rate':ratio(6,4)}
    return report


def gate(rows,out,cfg):
    selection = out.get('selector/joint')
    passed = {'joint_selector_coverage':bool(selection and selection['mean']>=cfg['minimum_joint_selector_coverage'])}
    dissent = {}
    for other in ARMS[:-1]:
        name='combo-'+other
        amount=sum(any(root['choices']['combo']!=root['choices'][other] for root in row['roots']) for row in rows)
        dissent[name] = amount
        if other not in ('A','old'):
            continue
        values=out.get('current_hand/mix/'+name,{})
        coverage,effect,bound=(values.get(k) for k in ('coverage_on_different_action','effect_complete','joint_CI95'))
        passed[name+'_coverage'] = bool(amount>=cfg['minimum_disagreement_source_BO3'] and coverage and
                                         coverage['mean']>=cfg['minimum_disagreement_terminal_coverage'])
        min_effect = cfg['minimum_gain_vs_A'] if other=='A' else 0.
        passed[name+'_effect'] = bool(effect and bound and effect['mean']>=min_effect and bound[0]>cfg['minimum_CI_lower_exclusive'])
    return {'passed':all(passed.values()),'gates':passed,'disagreement_BO3':dissent}


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json')
        idle(state)
        phase=state['forward_phases']['HS4']['combo']
        if phase['status']!='holdout_archived' or verify(phase['analysis_runtime'])!=Path(__file__).resolve():
            raise ValueError('Only a complete new factorial holdout can be opened')
        protocol=read_json(verify(phase['protocol']))
        cfg=protocol['holdout']
        for binding in protocol['runtime_bindings']:
            verify(binding)
        holdout=read_json(verify(phase['holdout_metrics']))
        source=read_json(verify(phase['source_metrics']))
        slots=read_json(verify(source['slot_manifest']))['subjects']
        expected={row['series_id']:row for row in slots}
        rows=journal(holdout)
        if (len(rows)!=cfg['sources'] or set(expected)!={row['series_id'] for row in rows} or holdout['protocol']!=phase['protocol']
                or holdout['optimizer_steps'] or holdout['formal_BO3'] or any(protocol[key]!=value for key,value in holdout['models'].items())):
            raise ValueError('Independent cohort or selected model identities differ')
        for row in rows:
            if any(row[k]!=v for k,v in expected[row['series_id']].items()):
                raise ValueError('Native source archived slot differs')
            if not row.get('duplicate_preexisting_source') and (len(row['roots'])!=min(4,row['opportunities'])
                    or abs(sum(root['weight'] for root in row['roots'])-row['opportunities'])>1e-8):
                raise ValueError('Prerecorded whole-BO3 inclusion weighting differs')
            for root in row['roots']:
                if set(root['choices'])!=set(ARMS) or set(root['selector_status'])!=set(ARMS[1:]):
                    raise ValueError('Missing factorial arm')
                if root['banks'] and not root.get('selection_eval_rng_disjoint'):
                    raise ValueError('Shared selection and scoring randomness')
        prior=set(read_json(verify(protocol['exclusion_index']))['keys'])
        eligible,excluded=duplicate_filter(rows,[],prior)
        weights=read_json(verify(protocol['source_roster']))['opponent_weights']
        estimates=estimate(eligible,weights,cfg,protocol['selector']['worlds']) if eligible else {}
        decision=gate(eligible,estimates,cfg)
        sampled=[root for row in eligible for root in row['roots']]
        target=COMBO/'INDEPENDENT_HOLDOUT_RESULTS.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['protocol'],'models':holdout['models'],'source_BO3':len(eligible),
            'excluded_slots':excluded,'source_BO3_with_sampled_roots':sum(bool(row['roots']) for row in eligible),'sampled_roots':len(sampled),
            'selector_status':dict(Counter(f'{arm}:{status}' for root in sampled for arm,status in root['selector_status'].items())),
            'estimates':estimates,'decision':decision,'optimizer_steps':0,'formal_BO3':0})
        phase.update(status='holdout_passed' if decision['passed'] else 'closed_holdout_gate_not_met',analysis=ref(target))
        used=state['budget_used']
        used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib']+=target.stat().st_size/2**30
        if not decision['passed']:
            receipts={}
            for stage, ident in phase['runs'].items():
                run=ROOT/'runs'/ident
                names=['REGISTRATION.json','SOURCE_INPUTS.json','remote-job.json','remote-terminal.json','ARTIFACT_DOWNLOAD.json','attempts.json','metrics.json']
                names += [name for name in ('ssh-errors.log','RPC_RECOVERED.json','CONTROL_ERROR.json') if (run/name).exists()]
                receipts[stage]={'archive':original_archive(ident),'evidence':{name:ref(run/name) for name in names}}
            closure=COMBO/'COMBO_CLOSURE.json'
            atomic_json(closure,{'at':utcnow(),'status':phase['status'],'authority':phase['authority'],'protocol':phase['protocol'],
                'budget_amendment':phase['budget_amendment'],'fixture':phase['fixture'],'independent_holdout':phase['analysis'],
                'models':holdout['models'],'runs':receipts,'budget_delta':{k:used[k]-v for k,v in phase['baseline_budget_used'].items() if isinstance(v,(float,int))},
                'optimizer_steps':0,'formal_BO3':0})
            phase['closure']=ref(closure)
            used['new_workspace_artifacts_gib']+=closure.stat().st_size/2**30
        state.update(current_phase='HS4_COMBO_HOLDOUT_PASSED' if decision['passed'] else 'HS4_COMBO_CLOSED',
                     next_action='Admit independent formal BO3' if decision['passed'] else 'Archive closed after frozen gate decision')
        save(state)
        print(json.dumps({'BO3':len(eligible),'sampled_roots':len(sampled),'result':ref(target),**decision}),flush=True)


if __name__=='__main__':
    main()
