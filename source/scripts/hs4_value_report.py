"""Frozen ranking and action gates for the new independent pressure cohort."""
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS'] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_report import duplicate_filter, pair_differences
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK, VALUE, idle, original_archive

BANKS = ('current_hand','public')


def summarize_bo3(row, worlds):
    out = defaultdict(lambda:np.zeros(7))
    for root in row['roots']:
        weight = root['weight']
        complete = all(status=='complete' for status in root['selector_status'].values())
        out['selection'][:2] += weight*np.array([complete,1.])
        candidates = len(root['candidates'])
        total = worlds*candidates*(candidates-1)//2
        for bank in BANKS:
            pairs = root.get('ranking',{}).get(bank,[])
            full = [(i,j,y) for i,j,n,y in pairs if n==worlds]
            old_hits, new_hits, old_mse, new_mse = [], [], [], []
            for i,j,y in full:
                predicted = [root['selection_scores'][arm][i]-root['selection_scores'][arm][j] for arm in ('old','new')]
                old_mse.append((predicted[0]-y)**2)
                new_mse.append((predicted[1]-y)**2)
                if abs(y)>1e-8:
                    old, new = (.5 if abs(p)<=1e-8 else float(p*y>0) for p in predicted)
                    old_hits.append(old)
                    new_hits.append(new)
            for group in ('all','family='+row['family'],'seat='+str(row['candidate_seat'])):
                out[f'paired/{bank}/{group}'][:2] += weight*np.array([sum(pair[2] for pair in pairs),total])
                if old_mse:
                    out[f'MSE/{bank}/{group}'][:3] += weight*np.array([np.mean(old_mse),np.mean(new_mse),1.])
                if old_hits:
                    out[f'agreement/{bank}/{group}'][:3] += weight*np.array([np.mean(old_hits),np.mean(new_hits),1.])
            for other in ('A','old'):
                lower, upper, exact, count, changed = pair_differences(root,bank,'new',other,worlds)
                out[f'action/{bank}/new-{other}'] += weight*np.array([lower,upper,exact,count,worlds,changed*count,changed*worlds])
    return out


def estimate(rows, weights, settings, worlds):
    blocks = [summarize_bo3(row,worlds) for row in rows]
    tags = sorted(set().union(*blocks))
    if not tags:
        return {}
    data = np.asarray([[block.get(tag,np.zeros(7)) for tag in tags] for block in blocks])
    slots = defaultdict(list)
    for index, row in enumerate(rows):
        slots[row['opponent_id'],row['candidate_seat']].append(index)
    total = np.zeros((len(tags),7))
    n = settings['bootstrap_replicates']
    draws = np.zeros((n,len(tags),7))
    rng = np.random.default_rng(settings['paired_bootstrap_seed'])
    for (opponent,_), indices in sorted(slots.items()):
        size = len(indices)
        weight = weights[opponent]/(2*size)
        values = data[indices].reshape(size,-1)
        sample = rng.multinomial(size,[1/size]*size,size=n)
        total += weight*values.sum(axis=0).reshape(len(tags),7)
        draws += weight*(sample@values).reshape(n,len(tags),7)

    def result(point, samples):
        finite = np.isfinite(samples)
        if not np.isfinite(point) or not finite.any():
            return None
        return {'mean':float(point),'CI95':np.quantile(samples[finite],[.025,.975]).tolist()}

    report = {}
    with np.errstate(divide='ignore',invalid='ignore'):
        for index, tag in enumerate(tags):
            point, sample = total[index], draws[:,index].T
            def ratio(a,b):
                return result(point[a]/point[b],sample[a]/sample[b])
            if tag=='selection' or tag.startswith('paired/'):
                report[tag] = ratio(0,1)
            elif tag.startswith('action/'):
                lower, upper = ratio(0,4), ratio(1,4)
                report[tag] = {'paired_gain':ratio(2,3),'joint_CI95':[lower['CI95'][0],upper['CI95'][1]] if lower and upper else None,
                               'disagreement_rate':ratio(6,4),'paired_terminal_coverage_on_disagreement':ratio(5,6)}
            else:
                a,b = (1,0) if tag.startswith('agreement/') else (0,1)
                report[tag] = {'old':ratio(0,2),'new':ratio(1,2),
                               'improvement':result((point[a]-point[b])/point[2],(sample[a]-sample[b])/sample[2])}
    return report


def decide(rows, estimates, settings):
    def measure(key, statistic, default):
        return statistic(estimates[key]) if estimates.get(key) is not None else default

    def mean(key):
        return measure(key,lambda m:m['mean'],0.)

    def meets(key, threshold, lower):
        effect = estimates.get(key,{}).get('improvement')
        return bool(effect and effect['mean']>=threshold and effect['CI95'][0]>lower)

    gates = {'joint_selector_coverage':mean('selection')>=settings['minimum_joint_root_coverage'],
             'ranking_terminal_coverage':mean('paired/current_hand/all')>=settings['minimum_paired_terminal_coverage'],
             'rank_direction':meets('agreement/current_hand/all',settings['minimum_rank_gain'],settings['minimum_rank_gain_CI_lower_exclusive']),
             'pair_gap_MSE':meets('MSE/current_hand/all',0.,settings['minimum_gap_MSE_improvement_CI_lower_exclusive'])}
    disagreements = {}
    for arm in ('A','old'):
        contrast = 'new-'+arm
        dissent = sum(any(root['choices']['new']!=root['choices'][arm] for root in row['roots']) for row in rows)
        disagreements[contrast] = dissent
        action = estimates.get('action/current_hand/'+contrast,{})
        covered = action.get('paired_terminal_coverage_on_disagreement')
        gain, bound = action.get('paired_gain'), action.get('joint_CI95')
        gates[contrast+'_coverage'] = bool(covered and covered['mean']>=settings['minimum_paired_terminal_coverage']
                                         and dissent>=settings['minimum_disagreement_source_BO3'])
        point = settings['minimum_action_gain_vs_A'] if arm=='A' else 0.
        gates[contrast+'_effect'] = bool(gain and bound and bound[0]>settings['minimum_action_CI_lower_exclusive'] and gain['mean']>=point)
    return {'passed':all(gates.values()),'gates':gates,'disagreement_source_BO3':disagreements}


def main():
    began = time.monotonic()
    with exclusive(LOCK):
        state = read_json(AUTONOMY/'state.json')
        idle(state)
        phase = state['forward_phases']['HS4']['value']
        if phase['status']!='holdout_archived':
            raise ValueError('Only the complete registered blind value cohort can be opened')
        if verify(phase['analysis_runtime']) != Path(__file__).resolve():
            raise ValueError('Independent analysis implementation differs from its sealed identity')
        protocol = read_json(verify(phase['protocol']))
        roster = read_json(verify(protocol['source_roster']))
        holdout = read_json(verify(phase['holdout_metrics']))
        fit = read_json(verify(phase['fit_metrics']))
        src = read_json(verify(phase['source_metrics']))
        manifest = read_json(verify(src['slot_manifest']))
        expected = {row['series_id']:row for row in manifest['subjects']}
        rows = list(map(json.loads,verify(holdout['source_journal']).read_bytes().splitlines()))
        if (len(rows)!=protocol['holdout']['sources'] or set(expected)!={row['series_id'] for row in rows}
                or fit['selected']['checkpoint']!=holdout['model'] or holdout['protocol']!=phase['protocol']
                or holdout['new_optimizer_steps'] or holdout['new_formal_BO3']):
            raise ValueError('Blind holdout roster, model or settings differ')
        for row in rows:
            if any(row[key]!=value for key,value in expected[row['series_id']].items()):
                raise ValueError('Original source identity changed')
            if not row.get('duplicate_preexisting_source') and (len(row['roots'])!=min(row['opportunities'],4)
                    or abs(sum(root['weight'] for root in row['roots'])-row['opportunities'])>1e-8):
                raise ValueError('Root inclusion weights changed')
            if any(root.get('banks') and not root.get('selection_eval_rng_disjoint') for root in row['roots']):
                raise ValueError('Value selection and scoring randomness intersected')
        prior = set(read_json(verify(protocol['exclusion_index']))['keys'])
        prior.update(row[field] for row in read_json(verify(fit['corpus']))['sources'] for field in ('source_SHA256','public_trajectory_SHA256'))
        eligible, excluded = duplicate_filter(rows,[],prior)
        if excluded!=holdout['excluded']:
            raise ValueError('Local repetition check differs from the blind remote roster')
        estimates = estimate(eligible,roster['opponent_weights'],protocol['holdout'],protocol['selector']['worlds'])
        decision = decide(eligible,estimates,protocol['holdout'])
        result = VALUE/'INDEPENDENT_HOLDOUT_RESULTS.json'
        roots = [root for row in eligible for root in row['roots']]
        atomic_json(result,{'at':utcnow(),'protocol':phase['protocol'],'model':holdout['model'],
            'source_BO3':len(eligible),'excluded_slots':excluded,'source_BO3_with_sampled_roots':sum(bool(row['roots']) for row in eligible),
            'sampled_roots':len(roots),'selector_status':dict(Counter(f'{name}:{status}' for root in roots for name,status in root['selector_status'].items())),
            'estimates':estimates,'decision':decision,'new_formal_BO3':0})
        phase.update(analysis=ref(result),status='holdout_passed' if decision['passed'] else 'closed_holdout_gate_not_met')
        used = state['budget_used']
        if not decision['passed']:
            receipts = {}
            for stage, ident in phase['runs'].items():
                archive = original_archive(ident)
                run = ROOT/'runs'/ident
                names = ['REGISTRATION.json','SOURCE_INPUTS.json','remote-job.json','remote-terminal.json','ARTIFACT_DOWNLOAD.json','attempts.json','metrics.json']
                names += [name for name in ('ssh-errors.log','RPC_RECOVERED.json','CONTROL_ERROR.json') if (run/name).exists()]
                receipts[stage] = {'original_archive':archive,'receipts':{name:ref(run/name) for name in names}}
            target = VALUE/'VALUE_CLOSURE.json'
            atomic_json(target,{'at':utcnow(),'status':phase['status'],'authority':phase['authority'],'protocol':phase['protocol'],
                'fixture':phase['fixture'],'budget_amendment':phase['budget_amendment'],'fit_metrics':phase['fit_metrics'],
                'selected_checkpoint':holdout['model'],'independent_holdout':ref(result),'case_receipts':receipts,
                'formal_BO3':0,'budget_delta':{k:used[k]-v for k,v in phase['baseline_budget_used'].items() if isinstance(v,(float,int))}})
            phase['closure'] = ref(target)
            used['new_workspace_artifacts_gib'] += target.stat().st_size/2**30
        used['cpu_job_wall_hours'] += (time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib'] += result.stat().st_size/2**30
        state.update(current_phase='HS4_VALUE_HOLDOUT_PASSED' if decision['passed'] else 'HS4_VALUE_CLOSED',
                     next_action='Admit independent formal BO3' if decision['passed'] else 'Archive closed after frozen independent gate result')
        save(state)
        print(json.dumps({'source_BO3':len(eligible),'roots':len(roots),'result':ref(result),**decision}),flush=True)


if __name__=='__main__':
    main()
