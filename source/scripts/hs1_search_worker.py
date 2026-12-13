"""Actual native frozen-D search profiling and fixed410-BO3 comparisons."""
from pathlib import Path
import copy,json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import torch
import numpy as np
from ptcg_lab.io import read_json,atomic_json,append_series,sha256,utcnow
from ptcg_lab import evaluate


def diagnostics(row):
    values=row['policy_diagnostics'][row['candidate_seat']]
    trace=[];stats={}
    for value in values:
        if 'HS1_profile_trace' in value:trace.extend(value['HS1_profile_trace'])
        if 'searched' in value:stats=value
    return trace,stats


def run_series(make,template,candidate,opponent,sid,folder):
    cfg={'candidate':candidate,'reference':opponent['policy'],'policy_seed':template['policy_seed'],
        'cell_id':candidate['id']+'__'+opponent['policy']['id'],'save_all_replays':True,
        'reference_process_isolation':True,'environment_seed_exposed':False,'paired_environment_replay_claimed':False}
    row=evaluate.play_series(make,cfg,sid,folder)
    row.update(candidate_id=candidate['id'],opponent_id=opponent['policy']['id'],runtime_platform=sys.platform,
        hypothetical_branches_PPO_credit=0)
    return row


def profile(p,job,folder,template):
    make=evaluate.load_official(folder,'-search-profile');trace=[];games=[];opponent=template['profile_opponent']
    for sid in range(6):
        if len(trace)>=200 or time.time()>p['work_deadline_unix']-120:break
        spec=copy.deepcopy(template['search_spec']);spec.update(id='HS1-profile-shadow',posterior_mode='learned',
            candidates=6,wall_seconds=2.,profile_shadow=True,profile_limit=200-len(trace),verify_real_memory=True)
        row=run_series(make,template,spec,opponent,sid,folder);games.append(row);records,stats=diagnostics(row);trace.extend(records)
        atomic_json(job/'progress.json',{'at':utcnow(),'case':'HS1_search_profile','profiled_states':len(trace),'target_states':200,'complete_BO3':len(games)})
        if row['result']=='error' or row['policy_invalid_count']:break
    completed=[r for r in trace if r.get('candidate_count',0)>=2 and r['status']=='complete']
    valid=len(trace)==200 and len(completed)>=50 and all(r['result']!='error' and not r['policy_invalid_count'] and not r['internal_random_fallback_count'] for r in games)
    budget=None;bench=[]
    if valid:
        observed=evaluate.quantile([r['elapsed_seconds'] for r in completed],.99)
        candidates=6 if observed<=.30 else 4 if observed<=.60 else 2
        wall=min(.75,max(.10,1.3*observed*candidates/6+.02))
        budget={'at':utcnow(),'worlds':8,'candidates':candidates,'rollout_steps':24,'wall_seconds':wall,
            'risk_weight':0,'profile_p99_complete_grid_seconds':observed,'selection_rule':template['budget_rule'],
            'actual_profiled_states':len(trace),'actual_completed_grids':len(completed),'no_development_outcome_seen':True}
        atomic_json(folder/'FROZEN_SEARCH_BUDGET.json',budget)
        for i,mode in enumerate(('uniform','learned')):
            if time.time()>p['work_deadline_unix']-120:break
            spec=copy.deepcopy(template['search_spec']);spec.update(id='HS1-actual-'+mode,posterior_mode=mode,
                candidates=candidates,wall_seconds=wall,verify_real_memory=True)
            row=run_series(make,template,spec,opponent,20+i,folder);bench.append(row)
            if row['result']=='error' or row['policy_invalid_count']:break
        valid=valid and len(bench)==2 and all(r['result']!='error' and not r['policy_invalid_count'] and not r['internal_random_fallback_count'] and diagnostics(r)[1].get('searched',0)>0 for r in bench)
    result={'at':utcnow(),'case':'HS1_search_profile','complete':True,'accepted':valid,
        'actual_profiled_training_states':len(trace),'actual_complete_native_search_grids':len(completed),
        'source_original_D':template['D']['model_sha256'],'predictor':template['predictor'],
        'budget':budget,'profile_BO3':len(games),'both_actual_modes_complete_BO3':len(bench),
        'both_modes_real_D_echo_and_no_GRU_branch_mutation_checked':valid,'new_optimizer_steps':0,
        'profile_trace_file':'PROFILE_TRACE.json','native_mode_benchmarks':bench,
        'engineering_only_not_strength_evidence':True}
    atomic_json(folder/'PROFILE_TRACE.json',{'trace':trace,'profile_games':games});return result


def native(p,job,folder,template):
    binding=p['schedule'];assert sha256(ROOT/binding['path'])==binding['sha256'];schedule=read_json(ROOT/binding['path'])
    candidate=schedule['policies'][p['candidate_id']];tasks=schedule['tasks'][p['candidate_id']]
    make=evaluate.load_official(folder,'-'+p['candidate_id']);rows=evaluate.recover_rows(folder);done={r['series_id'] for r in rows}
    assert len(done)==len(rows) and done<={r['series_id'] for r in tasks}
    task_map={r['series_id']:r for r in tasks}
    assert all(r['candidate_id']==p['candidate_id'] and r['opponent_id']==task_map[r['series_id']]['opponent_id'] for r in rows)
    def report():
        result={'at':utcnow(),'case':'HS1_search_native','complete':len(rows)==410,'candidate_id':p['candidate_id'],
            'series_returned':len(rows),'series_target':410,'summary':evaluate.summarize(rows),'new_optimizer_steps':0,
            'schedule':binding,'native_unseeded_no_paired_environment_claim':True}
        atomic_json(folder/'metrics.json',result);atomic_json(job/'progress.json',result);return result
    report()
    for task in tasks:
        if task['series_id'] in done:continue
        if time.time()>p['work_deadline_unix']-90:break
        row=run_series(make,template,candidate,schedule['opponents'][task['opponent_id']],task['series_id'],folder)
        rows.append(row);done.add(row['series_id']);append_series(folder/'series.jsonl',row);report()
        if row['result']=='error':break
    result=report()
    if result['complete'] and p['candidate_id']=='S2':
        analysis=compare_search(p,folder,rows,schedule)
        atomic_json(folder/'SEARCH_COMPARISON_RESULTS.json',analysis)
        result['search_analysis']={'path':(folder/'SEARCH_COMPARISON_RESULTS.json').relative_to(ROOT).as_posix(),'sha256':sha256(folder/'SEARCH_COMPARISON_RESULTS.json')}
    return result


def compare_search(p,folder,own_rows,schedule):
    protocol=read_json(ROOT/schedule['search_protocol']['path'])
    assert sha256(ROOT/schedule['search_protocol']['path'])==schedule['search_protocol']['sha256']
    all_rows=list(own_rows)
    for variant in ('S0','S1'):
        binding=p['analysis_inputs'][variant];assert sha256(ROOT/binding['path'])==binding['sha256']
        all_rows.extend(json.loads(line) for line in (ROOT/binding['path']).read_text().splitlines() if line.strip())
    assert len(all_rows)==1230 and len({(r['candidate_id'],r['series_id']) for r in all_rows})==1230
    reliable=all(r['result']!='error' and r['statuses']==['DONE','DONE'] and not r['policy_invalid_count'] and not r['internal_random_fallback_count'] for r in all_rows)
    weights=protocol['primary_full_original_panel_weights'];comparisons={}
    for left,right,seed in [('S2','S0',2026111601),('S2','S1',2026111602),('S1','S0',2026111603)]:
        rng=np.random.default_rng(seed);samples=np.zeros(20000);point=0.
        for opponent,weight in weights.items():
            for seat in (0,1):
                def scores(arm):
                    values=[r for r in all_rows if r['candidate_id']==arm and r['opponent_id']==opponent and r['candidate_seat']==seat]
                    assert len(values)==5
                    return np.array([1. if r['result']=='win' else .5 if r['result']=='draw' else 0. for r in values])
                a,b=scores(left),scores(right);point+=.5*weight*(a.mean()-b.mean())
                for start in range(0,20000,500):
                    samples[start:start+500]+=.5*weight*(a[rng.integers(5,size=(500,5))].mean(1)-b[rng.integers(5,size=(500,5))].mean(1))
        interval=np.quantile(samples,[.025,.975]).tolist();comparisons[left+'_minus_'+right]={'point_score_gain':float(point),'CI95':interval,
            'promising':bool(reliable and point>=.02 and interval[0]>0),'bootstrap_replicates':20000,'seed':seed,'environment_pairing_claimed':False}
    summaries={arm:evaluate.summarize([r for r in all_rows if r['candidate_id']==arm]) for arm in ('S0','S1','S2')}
    groups={}
    for name,group_weights in schedule['supplemental_group_weights'].items():
        values={}
        for arm in ('S0','S1','S2'):
            score=0.
            for opponent,weight in group_weights.items():
                selected=[r for r in all_rows if r['candidate_id']==arm and r['opponent_id']==opponent];assert len(selected)==10
                score+=weight*np.mean([1. if r['result']=='win' else .5 if r['result']=='draw' else 0. for r in selected])
            values[arm]=float(score)
        groups[name]={'weights':group_weights,'weighted_scores':values,'BO3_per_arm':10*len(group_weights),'descriptive_only':True}
    operations={}
    for arm in ('S1','S2'):
        totals={}
        for row in all_rows:
            if row['candidate_id']!=arm:continue
            _,stats=diagnostics(row)
            for key in ['eligible','searched','changed','budget_fallbacks','incompatible_prior','missing_search_token','engine_errors','root_worlds','native_steps','leaf_predictions','posterior_calls','compute_seconds']:
                totals[key]=totals.get(key,0)+stats.get(key,0)
        operations[arm]=totals
    return {'at':utcnow(),'complete':True,'reliable':reliable,'actual_BO3':1230,'summaries':summaries,'comparisons':comparisons,
        'search_promising_gate_passed':comparisons['S2_minus_S0']['promising'] and comparisons['S2_minus_S1']['promising'],
        'configured_budget':schedule['budget'],'actual_operations':operations,'weights':weights,'original_group_diagnostics':groups,
        'all_original_errors_losses_and_timeouts_retained':True,'known_development_panel_not_independent_final_strength_evidence':True,
        'no_new_PPO_or_champion_or_submission':True}


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);folder=ROOT/p['output_folder'];folder.mkdir(parents=True,exist_ok=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv';torch.set_num_threads(1)
    ref=p['template'];assert sha256(ROOT/ref['path'])==ref['sha256'];template=read_json(ROOT/ref['path'])
    for binding in [template['predictor'],template['prediction_admission']]:assert sha256(ROOT/binding['path'])==binding['sha256']
    assert read_json(ROOT/template['prediction_admission']['path'])['prediction_admission_passed']
    result=profile(p,job,folder,template) if p['case']=='HS1_search_profile' else native(p,job,folder,template)
    atomic_json(folder/'metrics.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for file in folder.rglob('*'):
            if file.is_file():archive.write(file,file.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
