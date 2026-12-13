"""Freeze the Switch response, then reuse the serial independent runner."""
import argparse
from contextlib import ExitStack
from math import ceil,sqrt
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts import hs4_prize_validation_control as runner
from scripts.hs4_attack_follow_report import read_rows
from scripts.hs4_prize_reply_component_report import compare
from scripts.hs4_register import AUTONOMY,priority,ref,verify
from scripts.hs4_residual_prize_control import STUDY,load,publish
from scripts.hs4_value_control import LOCK

VALIDATOR='scripts/hs4_residual_prize_validation.py'
SOURCE='scripts/hs4_prize_validation_source.py'


def read_component():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='component_archived':
            raise ValueError('The prior matched-world component must finish')
        audit=read_json(verify(phase['protocol'])); temp=read_json(verify(audit['prior_independent_protocol']))
        cont=read_json(verify(audit['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
        idx=read_json(verify(audit['development_inventory'])); ledger=read_json(verify(phase['component']))
        pairs=read_rows(ledger['journal']); census=[r for b in idx['blocks'] for r in read_rows(b['old_census'])]
        if [r['source_SHA256'] for r in pairs]!=[r['source_SHA256'] for r in idx['subjects']]:
            raise ValueError('The repair reused a different development population')
        result=compare(pairs,census,roster,temp['bootstrap'])
        mechanism=read_json(verify(phase['component_protocol']))['mechanical_minimum']
        verified=(result['changed_source_BO3']>=mechanism['sources'] and len(result['changed_by_seat'])>=mechanism['seats']
                  and len(result['changed_by_opponent'])>=mechanism['opponents'])
        table={}
        for kind in ('unanimous_miss','other_factual_positive','factual_negative'):
            rows=[r for r in pairs if r['class']==kind]
            table[kind]=compare(rows,census,roster,temp['bootstrap'])
        target=STUDY/'SWITCH_COMPONENT_DEVELOPMENT.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['component_protocol'],'native_metric':phase['component'],
            'development_BO3':len(pairs),'operationally_verified':verified,**result,'three_factual_strata':table,
            'new_independent_BO3_opened':0})
        phase.update(status='fixture_admitted' if verified else 'repair_not_reproduced',component_development=ref(target))
        publish(state,phase['status'],'Verify reference search parity before any new series',began,(target,))
        print(json.dumps({'result':phase['component_development'],'switch_executed_sources':result['changed_source_BO3'],
                          'mixed_gain':result['all']['mean/gain'],'eligible':verified}),flush=True)


def fixture_worker(config_path):
    import torch
    from scripts.hs4_pressure_probe import load_models
    from scripts.hs4_residual_prize_validation import pair_row
    torch.set_num_threads(1)
    cfg=read_json(config_path); audit=read_json(verify(cfg['protocol']))
    cont=read_json(verify(audit['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
    sample=read_json(verify(audit['development_inventory'])); prev=read_json(verify(audit['prior_independent_protocol']))
    old={x['source_SHA256']:x for b in sample['blocks'] for x in read_rows(b['old_pairs'])}
    picks=[]
    for group in ('unanimous_miss','other_factual_positive','factual_negative'):
        eligible=[r for r in sample['subjects'] if r['class']==group]
        picks.append(min(eligible,key=lambda r:priority('residual-prize-parity:'+r['source_SHA256'])))
    shared=[]; check=lambda:None; verification=[]
    assets=load_models(cont,roster,roster['windows_native'])
    with ExitStack() as stack:
        archive={b['cohort']:stack.enter_context(ZipFile(verify(b['archive']))) for b in sample['blocks']}
        seeds={b['cohort']:read_json(verify(b['schedule']))['policy_seed'] for b in sample['blocks']}
        for row in picks:
            target=old[row['source_SHA256']]; c=row['cohort']
            tested=pair_row(archive[c],row,roster,seeds[c],assets,shared,prev['search'],check)
            a=tested['native']; b=target['native']
            proof={'source':row['source_SHA256'],'partition':row['class'],
                'reference_prizes':a['probability']['prior']==b['probability']['corrected'],
                'reference_choice':a['choice']['prior']==b['choice']['corrected'],
                'reference_terminal_worlds':a['terminal']==b['terminal'],'separate_banks':a['rng_streams_disjoint'],
                'real_prize_label':tested['factual_prizes']==target['factual_prizes']}
            if not all(v for k,v in proof.items() if k not in ('source','partition')):
                raise ValueError(f'Inherited reference evaluation differs on fixture {proof}')
            verification.append(proof)
    atomic_json(config_path.parent/'VALIDATION_PARITY.json',{'at':utcnow(),'parameters':ref(config_path),
        'runtime':[ref(ROOT/VALIDATOR),ref(ROOT/'ptcg_lab/hs4_switch_prize_response.py')],'engineering_only':True,'passed':True,
        'all_conditions':verification,'actual_source_bo3_used_for_new_holdout':0})


def fixture():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='fixture_admitted':
            raise ValueError('Expected the verified same-world own Switch result')
        cfg=STUDY/'PARITY_PARAMETERS.json'
        atomic_json(cfg,{'protocol':phase['protocol'],'component':phase['component_protocol'],'hard_seconds':300})
        with (STUDY/'PARITY_LOG.txt').open('w',encoding='utf-8') as log:
            result=subprocess.run([sys.executable,str(Path(__file__)),'fixture-worker',str(cfg)],cwd=ROOT,
                                  stdout=log,stderr=log,timeout=300)
        if result.returncode:
            raise RuntimeError(f'Parity engineering exited {result.returncode}')
        found=STUDY/'VALIDATION_PARITY.json'; receipt=read_json(found)
        if not receipt['passed'] or len(receipt['all_conditions'])!=3:
            raise ValueError('Incomplete runtime parity')
        phase.update(status='freeze_blind_admitted',fixture=ref(found))
        publish(state,phase['status'],'Freeze sample sizes and same-setting independent comparisons',began,(cfg,found,STUDY/'PARITY_LOG.txt'))
        print(json.dumps({'fixture':phase['fixture'],'whole_BO3':3}),flush=True)


def freeze_blind():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='freeze_blind_admitted':
            raise ValueError('Need complete prior-search parity')
        audit=read_json(verify(phase['protocol'])); previous=state['forward_phases']['HS4']['prize_reply']
        blind_prev=read_json(verify(previous['blind_protocol'])); prior=read_json(verify(previous['blind_result']))
        fixture_result=read_json(verify(phase['fixture']))
        for item in fixture_result['runtime']:
            verify(item)
        current=read_json(verify(phase['component_development'])); cal=current['all']
        old_cfg=read_json(verify(audit['continuity_protocol'])); schedule_basis=read_json(verify(old_cfg['development_schedule']))
        target_effect=.025; z=1.959963985+.841621234
        changed_var=prior['selection']['changed_sample_variance']; changed_lcb=prior['exposure']['representative_policy_change']['CI95'][0]
        trigger_lcb=prior['exposure']['any_public_trigger']['CI95'][0]
        needed=max(30,ceil(changed_var*(z/target_effect)**2))
        previous_bias=cal['mean/candidate_bias']; residual=abs(previous_bias['point'])-.15
        required_cal=100
        if residual>0:
            v=(previous_bias['CI95'][1]-previous_bias['CI95'][0])*sqrt(current['development_BO3'])/(2*1.959963985)
            required_cal=max(required_cal,ceil(v**2*(z/residual)**2))
        first=ceil(max(3072,required_cal/trigger_lcb)/1024)*1024
        projected=ceil(max(first,needed/changed_lcb)/16)*16
        bytes_per=ceil(max(verify(read_json(verify(x['metrics']))['source_archive']).stat().st_size/1024
                           for x in previous['source_metrics'])*3.6)
        bytes_available=shutil.disk_usage(ROOT).free-22*2**30
        maximum_by_storage=(bytes_available//bytes_per//16)*16
        sources=min(projected,maximum_by_storage); first=min(first,sources)
        if sources<3072:
            raise ValueError('Physical disk cannot support the prespecified first independent sample')
        n_first=ceil(first/1024)
        exact_cost=lambda key:max(read_json(verify(r))[0]['counted_execution_seconds'] for r in previous[key])
        a=exact_cost('blind-source_attempts'); b=exact_cost('blind-pairs_attempts')
        orders=[]; files=[]; costs=[]
        for i,offset in enumerate(range(0,sources,1024),1):
            amount=min(1024,sources-offset)
            schedule=STUDY/f'BLIND_BLOCK_{i:03d}_SCHEDULE.json'; order=STUDY/f'BLIND_BLOCK_{i:03d}_ORDER.json'
            atomic_json(schedule,{**schedule_basis,'at':utcnow(),'policy_seed':20261127000+i,'source_BO3':amount,
                          'opponents':[{**r,'BO3':amount//8} for r in schedule_basis['opponents']]})
            source_limit=ceil(1.3*a*amount/1024)+850; pair_limit=ceil(1.4*b*amount/1024)+650
            estimate=amount*bytes_per+2**26
            atomic_json(order,{'at':utcnow(),'cohort':f'residual-independent-{i:03d}','ordinal':i,'source_BO3':amount,
                'schedule':ref(schedule),'blind-source_seconds':source_limit,'blind-pairs_seconds':pair_limit,
                'estimated_bytes':estimate,'transport_retries_max':8})
            files.extend((schedule,order)); orders.append(ref(order)); costs.append((source_limit+pair_limit,estimate))
        p,before,new=runner.budget_values(state,sum(x[0] for x in costs[:n_first]),n_first*2,
                                           sum(x[1] for x in costs[:n_first])+2**30)
        dst=STUDY/'BLIND_PREREGISTRATION.json'
        atomic_json(dst,{'at':utcnow(),'audit_protocol':phase['protocol'],'component':phase['component_protocol'],
            'component_development':phase['component_development'],'original_candidate_parity':phase['fixture'],
            'source_BO3':sources,'first_joint_readout_sources':first,'first_joint_readout_blocks':n_first,
            'source_orders':orders,'preexisting_hashes':audit['fresh_exclusion_index'],'fold_seed':20261125989,
            'thresholds':audit['independent_gates'],'bootstrap':{'bootstrap':20000,'seed':20261125970},
            'search':{**blind_prev['search'],'rng':{'calibration':20261125991,'selection':20261125992,'terminal':20261125993}},
            'selection_design':'A chooses once at the root. Compare the same valid attack and EndTurn under old and rule responses, '
                'both holding the already-frozen retreat component. Candidate extends only own Switch. Evaluate both actions on a separate '
                'random bank with the same unchanged original terminal evaluators used in the preceding study. '
                'Calibrate the distinct official EndTurn facts using separate independent worlds. Never score a chosen action on its own selection draw.',
            'blind_comparison_constant':cal['factual']['point'],
            'baseline_constant_offset':cal['factual']['point']-cal['mean/original']['point'],
            'power':{'historical_source_changed_variance':changed_var,'lower_change_frequency_across_source_BO3':changed_lcb,
                'lower_trigger_frequency':trigger_lcb,'complete_desired':projected,'budget_ceiling':maximum_by_storage,
                'planned_changed_for_80_percent_power':needed,'planned_calibration_sources':required_cal,
                'practical_changed_terminal_effect':target_effect,'maximum_fixed_complete_BO3':sources,
                'time_scale_from':previous['blind_result']},
            'stopping':'Open both endpoints only after the complete first cohort. Stop early solely when the entire two-sided '
                '95 percent calibration bias CI is outside ±15 points and coverage passes. Otherwise collect remaining frozen sources. '
                'No interim positive promotion or adaptive sample changes. Both endpoints must pass before formal BO3.',
            'budget_before':before,'budget_after':new,
            'runtime':[ref(ROOT/f) for f in (VALIDATOR,SOURCE,'scripts/hs4_prize_validation_control.py',
                'scripts/hs4_prize_validation_report.py','scripts/hs4_residual_prize_validate_control.py','scripts/hs4_residual_prize_component.py',
                'ptcg_lab/hs4_switch_prize_response.py','ptcg_lab/hs4_prize_response.py','scripts/hs4_prize_reply_validation.py',
                'scripts/hs4_attack_continuity_worker.py','scripts/hs4_attack_continuity_recover_source.py','ptcg_lab/evaluate.py')]})
        atomic_json(AUTONOMY/'policy.json',p)
        phase.update(status='blind-source_admitted',blind_protocol=ref(dst),active_blind_block_end=n_first)
        publish(state,phase['status'],'Collect all fixed first-stage sources before reading any independent results',began,(*files,dst))
        print(json.dumps({'blind_protocol':phase['blind_protocol'],'first_BO3':first,'full_BO3_if_needed':sources,'first_blocks':n_first}),flush=True)


def continue_in_fixed_runner(mode):
    # Bind the prior finite runner to this study only in this fresh CLI process.
    # This preserves its archived implementation and job/lease semantics byte for byte.
    runner.STUDY=STUDY
    runner.load=load
    runner.publish=publish
    runner.VALIDATOR=VALIDATOR
    runner.SOURCE=SOURCE
    if mode=='score-blind':
        runner.score_blind()
    else:
        runner.dispatch(mode)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('component-result','fixture-worker','fixture','freeze-blind','blind-source','blind-pairs','score-blind'))
    cli.add_argument('parameter',nargs='?'); opt=cli.parse_args()
    if opt.mode=='component-result':
        read_component()
    elif opt.mode=='fixture':
        fixture()
    elif opt.mode=='fixture-worker':
        fixture_worker(Path(opt.parameter).resolve())
    elif opt.mode=='freeze-blind':
        freeze_blind()
    else:
        continue_in_fixed_runner(opt.mode)
