"""Freeze independent complete BO3 and gate selection against the retreat search."""
import argparse
import json
from math import ceil,sqrt
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts import hs4_prize_validation_control as runner
from scripts.hs4_joint_prize_audit import STUDY,load,publish,read_rows
from scripts.hs4_joint_prize_incremental import evaluate_both,incremental,joint_gates
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK

WORKER='scripts/hs4_joint_prize_screen.py'


def freeze_blind():
    started=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='independent_admitted':
            raise ValueError('Require a supported joint mechanism before independent collection')
        audit=read_json(verify(p['protocol'])); screen=read_json(verify(p['screen_protocol']))
        d=read_json(verify(p['development_result']))
        if not d['candidate_admitted'] or not d['joint_source_ids']:
            raise ValueError('No positive factual root achieved both apparent prize recovery and a selection change')
        for f in screen['runtime']:
            verify(f)
        prior=s['forward_phases']['HS4']['residual_prize']
        prev=read_json(verify(prior['blind_result'])); old_blind=read_json(verify(prior['blind_protocol']))
        cont=read_json(verify(audit['continuity_protocol'])); schedule_base=read_json(verify(cont['development_schedule']))
        roster=read_json(verify(cont['source_roster'])); idx=read_json(verify(audit['development_inventory']))
        metrics=read_json(verify(p['screen'])); rows=read_rows(metrics['journal']); census=[r for u in idx['blocks'] for r in read_rows(u['census'])]
        plan=incremental(rows,census,roster,old_blind['bootstrap'])
        cal=d['calibration_and_selection']['calibration']; bias=cal['corrected/bias']
        quantile=1.959963985+.841621234; target=audit['inherited_gate']['min_changed_terminal_gain']
        var=max(plan['sample_variance'] or 0,prev['selection']['changed_sample_variance'])
        necessary_disagree=max(30,ceil(var*(quantile/target)**2))
        prevalence=plan['fraction_complete_source_disagreement']; low=prevalence['CI95'][0]
        trigger_low=prev['exposure']['any_public_trigger']['CI95'][0]; margin=abs(bias['point'])-audit['inherited_gate']['max_absolute_bias']
        needed_cal=100
        if margin>0:
            sigma=(bias['CI95'][1]-bias['CI95'][0])*sqrt(len(rows))/(2*1.959963985)
            needed_cal=max(100,ceil(sigma**2*(quantile/margin)**2))
        head=ceil(max(3072,needed_cal/trigger_low)/1024)*1024
        theoretical=ceil(max(head,necessary_disagree/low)/16)*16 if low>0 else None
        source_bytes=ceil(max(verify(read_json(verify(b['metrics']))['source_archive']).stat().st_size/1024
                                for b in prior['source_metrics'])*3.6)
        available=shutil.disk_usage(ROOT).free-22*2**30
        max_sources=(available//source_bytes//16)*16
        maximum=min(max_sources,theoretical) if theoretical is not None else max_sources
        head=min(head,maximum)
        if head<3072:
            raise ValueError('The authorized physical storage cannot support the minimum independent readout')
        start_blocks=ceil(head/1024)
        attempt_max=lambda k:max(read_json(verify(x))[0]['counted_execution_seconds'] for x in prior[k])
        runtime_src=attempt_max('blind-source_attempts'); runtime_pair=attempt_max('blind-pairs_attempts')
        order=[]; stage_cost=[]; files=[]
        for i,offset in enumerate(range(0,maximum,1024),1):
            amount=min(maximum-offset,1024)
            schedule=STUDY/f'BLIND_BLOCK_{i:03d}_SCHEDULE.json'; order_file=STUDY/f'BLIND_BLOCK_{i:03d}_ORDER.json'
            atomic_json(schedule,{**schedule_base,'at':utcnow(),'policy_seed':20261128000+i,'source_BO3':amount,
                'opponents':[{**x,'BO3':amount//8} for x in schedule_base['opponents']]})
            source_limit=ceil(1.3*runtime_src*amount/1024)+900
            pair_limit=ceil(1.45*runtime_pair*amount/1024)+700
            estimate=amount*source_bytes+2**26
            atomic_json(order_file,{'at':utcnow(),'cohort':f'joint-independent-{i:03d}','ordinal':i,
                'source_BO3':amount,'schedule':ref(schedule),'blind-source_seconds':source_limit,'blind-pairs_seconds':pair_limit,
                'estimated_bytes':estimate,'transport_retries_max':8})
            files.extend((schedule,order_file)); order.append(ref(order_file)); stage_cost.append((source_limit+pair_limit,estimate))
        policy,old_caps,new_caps=runner.budget_values(s,sum(k[0] for k in stage_cost[:start_blocks]),start_blocks*2,
                                             sum(k[1] for k in stage_cost[:start_blocks])+2**30)
        path=STUDY/'BLIND_PREREGISTRATION.json'
        atomic_json(path,{'at':utcnow(),'audit_protocol':p['protocol'],'component':p['screen_protocol'],
            'joint_development_result':p['development_result'],'response_factory':screen['response_factory'],
            'source_BO3':maximum,'first_joint_readout_sources':head,'first_joint_readout_blocks':start_blocks,
            'source_orders':order,'preexisting_hashes':audit['fresh_exclusion_index'],'fold_seed':20261126989,
            'thresholds':audit['inherited_gate'],'bootstrap':{'bootstrap':20000,'seed':20261126970},
            'search':{**screen['search'],'rng':{'calibration':20261126991,'selection':20261126992,'terminal':20261126993}},
            'blind_comparison_constant':cal['fact']['point'],'baseline_constant_offset':cal['fact']['point']-cal['prior']['point'],
            'incremental_gate':'On actual selection disagreements versus retreat, require the inherited +2.5 percentage-point gain, '
                'strict positive conservative interval and positive points under both evaluators, plus the inherited source, seat and opponent '
                'coverage. Also require the existing action-selection gate relative to frozen A. All triggered roots report both contrasts.',
            'selection_design':'One responder change only. Freeze legal root menu, retreat control, leaf predictor and threshold, and both paired '
                'evaluators. Estimate prize from a separate bank. Use independent random seeds for selection and conditional terminal scoring.',
            'planning':{'observed_complete_source_disagreement':prevalence,'estimated_terminal_variance':var,
                'required_disagreements_for_80_percent_power':necessary_disagree,'required_calibrated_sources':needed_cal,
                'trigger_frequency_lower_bound':trigger_low,'full_POWER_source_estimate':theoretical,'physical_budget_cap':max_sources,
                'power_limited':theoretical is None or maximum<theoretical,'prior_timing':prior['blind_result']},
            'stopping':'Read both endpoints only after the first fixed source cohort. If and only if the entire 95% calibration-bias CI is '
                'outside ±15 points with adequate calibration coverage, stop before the tail. Otherwise run the frozen tail within measured disk. '
                'The interim cannot authorize formal BO3. At the full readout both calibration and joint selection gates must pass.',
            'budget_before':old_caps,'budget_after_first':new_caps,
            'runtime':[ *screen['runtime'],ref(Path(__file__)),ref(ROOT/'scripts/hs4_joint_prize_incremental.py'),
                ref(ROOT/'scripts/hs4_prize_validation_report.py'),ref(ROOT/'scripts/hs4_prize_validation_control.py'),
                ref(ROOT/'scripts/hs4_prize_validation_source.py'),ref(ROOT/'scripts/hs4_attack_continuity_recover_source.py'),
                ref(ROOT/'ptcg_lab/evaluate.py')]})
        atomic_json(AUTONOMY/'policy.json',policy)
        p.update(status='blind-source_admitted',blind_protocol=ref(path),active_blind_block_end=start_blocks)
        publish(s,p['status'],'Collect fresh whole-source blocks under the fixed independent protocol',started,(*files,path))
        print(json.dumps({'blind':p['blind_protocol'],'first_BO3':head,'maximum_BO3':maximum,'first_blocks':start_blocks,
                         'development_disagreements':plan['disagreement_BO3'],'estimated_required':theoretical}),flush=True)


def run(mode):
    # The prior finite runner delegates locking, ownership, receipt validation and budget.
    runner.STUDY=STUDY; runner.load=load; runner.publish=publish; runner.VALIDATOR=WORKER
    if mode=='score-blind':
        runner.evaluate=evaluate_both; runner.gates=joint_gates
        runner.score_blind()
    else:
        runner.dispatch(mode)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze-blind','blind-source','blind-pairs','score-blind'))
    chosen=parser.parse_args().mode
    freeze_blind() if chosen=='freeze-blind' else run(chosen)
