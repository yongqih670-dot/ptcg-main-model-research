"""Run the original A, C and frozen C+ on 1,640 new BO3 each after offline admission."""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab import evaluate
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
from scripts.hs3_cplus_prepare import AUTONOMY, BASE, LOCK, PHASE, PROTOCOL, ref, save, verify
from scripts.hs3_eval_followthrough import EvaluationVariant, TARGET, MAX_TICKET, accepted_prefix, dispatch, get_authority, reattach
from scripts.hs3_report import strength


VARIANT=EvaluationVariant(BASE,PHASE,('A','C','Cplus'),'hs3-cplus-eval')
SEEDS={'Cplus_minus_A':2026112131,'Cplus_minus_C':2026112132,'C_minus_A':2026112133}


def seal(path, value):
    if path.exists():
        assert read_json(path)==value
    else:
        atomic_json(path,value)
    return ref(path)


def freeze(state):
    h=state['forward_phases'][PHASE]
    assert h['protocol']==ref(PROTOCOL)
    protocol=read_json(PROTOCOL)
    assert h['authority']==protocol['authority']
    admission=h.get('retest_gate',h['offline_gate'])
    authority=h.get('retest_authority',h['authority'])
    auth=read_json(verify(authority))
    if 'retest_authority' in h:
        retest=read_json(verify(h['retest_protocol']))
        assert retest['initial_protocol']==h['protocol'] and retest['authority']==authority
        assert admission==h['retest_gate'] and ref(BASE/'OFFLINE_GATE_REPORT.json')==h['offline_gate']
    assert auth['conditional_on_offline_gate']
    offline=read_json(verify(admission))
    assert offline['passed'] and auth['new_BO3_per_arm']==TARGET
    verify(offline['gate'])
    old=read_json(verify(protocol['old_design']))
    old_schedule=read_json(verify(protocol['old_schedules']))
    assert old['both_require_gain_ge']==.05 and old['both_CI95_lower_greater_than']==0
    assert protocol['fresh_policy_seed']!=old_schedule['policy_seed']
    design={'protocol':ref(PROTOCOL),'offline_gate':admission,'authority':authority,
       'fresh_tasks':old['fresh_tasks'],'new_BO3_per_arm':TARGET,'weights':old['weights'],
       'primary':['Cplus_minus_A','Cplus_minus_C'],'both_require_gain_ge':old['both_require_gain_ge'],
       'both_CI95_lower_greater_than':old['both_CI95_lower_greater_than'],'bootstrap_replicates':old['bootstrap_replicates'],
       'fresh_policy_seed':protocol['fresh_policy_seed'],'native_environment_pairing_claimed':False,'reused_outcomes':0}
    d=seal(BASE/'FRESH_COMPARISON_DESIGN.json',design)
    prior_c=old_schedule['policies']['C']
    agents={'A':old['D_original'],'C':prior_c,'Cplus':{**prior_c,'id':'HS3-Cplus','advantage_gate':offline['gate']}}
    s=seal(BASE/'FRESH_SCHEDULE.json',{'protocol':d,'tasks':design['fresh_tasks'],'weights':design['weights'],
         'opponents':old_schedule['opponents'],'policies':agents,'policy_seed':design['fresh_policy_seed'],
         'prior_HS3_BO3_reused':0,'prior_PF1_BO3_reused':0,'one_changed_inference_component':'C shared head gating only'})
    h.update(evaluation_compute_authority=authority,comparison_design=d,evaluation_schedule=s)
    if 'evaluation_storage_profile' not in h:
        old_profile=read_json(verify(state['forward_phases']['HS3']['evaluation_storage_profile']))
        profile={**old_profile,'authority':authority,'authority_canonical_sha256':authority['sha256'],
                 'scope':'HS3 C+ capacity previously measured; fresh admission per ticket required'}
        h['evaluation_storage_profile']=seal(BASE/'BASE_EVALUATION_STORAGE.json',profile)
    save(state)
    get_authority(state,VARIANT)
    return dict.fromkeys(VARIANT.arms,s),agents


def report():
    begun=time.monotonic()
    s=read_json(AUTONOMY/'state.json'); h=get_authority(s,VARIANT)
    assert not s['active_run_id'] and not LOCK.exists()
    endpoints={arm:accepted_prefix(h,arm,VARIANT) for arm in VARIANT.arms}
    assert all(n==TARGET for _,n,_ in endpoints.values())
    refs={a:ref(run/'metrics.json') for a,(run,_,_) in endpoints.items()}
    path=BASE/'CPLUS_COMPARISON_RESULTS.json'
    if path.exists():
        result=read_json(path)
        assert result['frozen_endpoints']==refs and result['protocol']==h['comparison_design']
    else:
        design=read_json(verify(h['comparison_design']))
        rows={a:sorted(read_series(folder/'series.jsonl'),key=lambda r:r['series_id']) for a,(_,_,folder) in endpoints.items()}
        scores,comparisons=strength(rows,design,VARIANT.arms,SEEDS)
        passed=all(comparisons[key]['passes_gate'] for key in design['primary'])
        classification=('improved_on_known_panel' if passed else
                       'regressed' if comparisons['Cplus_minus_A']['CI95'][1]<0 else 'inconclusive')
        result={'at':utcnow(),'complete_new_BO3':TARGET*len(VARIANT.arms),'weighted_scores':scores,'comparisons':comparisons,
                'summaries':{a:{**evaluate.summarize(r),'scope':'official Linux fresh BO3'} for a,r in rows.items()},
                'classification':classification,'passed_both_gates':passed,'frozen_endpoints':refs,
                'protocol':h['comparison_design'],'known_panel_only':True,'offline_gate':design['offline_gate'],
                'analysis_CPU_seconds':time.monotonic()-begun}
        atomic_json(path,result)
    binding=ref(path)
    if 'comparison_result' not in h:
        h.update(status='complete_'+result['classification'],comparison_result=binding,scientific_training_admitted=False)
        s['budget_used']['cpu_job_wall_hours']+=result['analysis_CPU_seconds']/3600
        s['budget_used']['new_workspace_artifacts_gib']+=path.stat().st_size/2**30
        s.update(current_phase='HS3_CPLUS_COMPLETE',next_action='Report the fixed C+ comparison and stop.')
        save(s)
    else:
        assert h['comparison_result']==binding
    print(json.dumps({'classification':result['classification'],'comparisons':result['comparisons']}),flush=True)


def evaluate_all(reattach_current=False):
    stop=time.monotonic()+68*3600
    with exclusive(BASE/'evaluation-controller.lock'):
        state=read_json(AUTONOMY/'state.json')
        schedules,agents=freeze(state)
        if reattach_current:
            reattach(VARIANT,schedules)
        for arm in VARIANT.arms:
            while True:
                if time.monotonic()+MAX_TICKET>=stop:
                    raise TimeoutError('C+ finite evaluation controller window reached')
                if dispatch(arm,schedules,agents,VARIANT):
                    break
        report()


if __name__=='__main__':
    if sys.argv[1:] not in ([],['--reattach']):
        raise SystemExit('Usage: hs3_cplus_evaluate.py [--reattach]')
    evaluate_all(bool(sys.argv[1:]))
