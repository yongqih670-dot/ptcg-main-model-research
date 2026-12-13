"""Fixed development BO3 for the actual shared model and reused rule variants."""
import os
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['OMP_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1'
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
import argparse,hashlib,json,multiprocessing,shutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,append_series,sha256,utcnow
from ptcg_lab import evaluate
from ptcg_lab.pb1_data_contract import deck_digest
FOLDER=ROOT/'research/autonomy/activations/PB2-coverage-20261111'
REVIEWED={'deffb774eab7':'MegaLopunny-MegaFroslass','7bb682b6f8ae':'MegaLopunny-CornerstoneOgerpon'}

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def link_copy(source,target):
    try:os.link(source,target)
    except OSError:shutil.copyfile(source,target)

def prepare():
    state=read_json(ROOT/'research/autonomy/state.json');arm=state['forward_phases']['PB2']['arms']['OPPONENT_BC']
    if not arm.get('training_finished'):raise ValueError('Actual shared opponent endpoint must be completely sealed')
    seal=read_json(ROOT/arm['latest_state_seal']['path'])
    if not seal['complete'] or seal['engineering_only']:raise ValueError('Use actual complete scientific weights, never a disposable probe')
    endpoint=ROOT/arm['exported_endpoint']['bundle_path']
    if sha256(endpoint/'model.pt')!=arm['exported_endpoint']['model']['sha256']:raise ValueError('Sealed model bytes changed')
    root=ROOT/'agents/learned/pb2-opponent-pool-v1';root.mkdir(exist_ok=True)
    plan=read_json(FOLDER/'FROZEN_NATIVE_DEVELOPMENT_PLAN.json')
    result=[]
    for item in plan['policies']:
        key=item['deck_sha256'];name=item['policy_id'];target=root/name
        source=endpoint if item['kind']=='zone_memory_rl' else ROOT/'agents/public/pb1-dhelmise-rule'
        deck=[]
        for cid,count in sorted(item['ids'].items(),key=lambda x:int(x[0])):deck.extend([int(cid)]*count)
        if len(deck)!=60 or deck_digest(deck)!=key:raise ValueError('Exact public deck identity differs')
        if not target.exists():
            shutil.copytree(source,target,copy_function=link_copy,ignore=shutil.ignore_patterns('deck.csv','spec.json','candidate-spec.json','__pycache__','*.pyc'))
            (target/'deck.csv').write_text('\n'.join(map(str,deck))+'\n',encoding='utf-8')
            spec=read_json(source/('spec.json' if item['kind']=='zone_memory_rl' else 'candidate-spec.json'))
            spec.pop('PB1_exact_deck_sha256',None);spec.pop('files',None)
            spec.update(id=name,path=target.relative_to(ROOT).as_posix(),kind=item['kind'],PB2_exact_deck_sha256=key,PB2_archetype=item['archetype'],PB2_policy_source='one actual shared adapted model' if item['kind']=='zone_memory_rl' else 'reused public Dhelmise rule with exact deck override')
            atomic_json(target/'spec.json',spec)
        spec=read_json(target/'spec.json')
        if deck_digest(list(map(int,(target/'deck.csv').read_text().split())))!=key:raise ValueError('Existing pool deck differs')
        result.append({**item,'spec':spec,'spec_ref':ref(target/'spec.json'),'model_or_code':ref(target/('model.pt' if item['kind']=='zone_memory_rl' else 'main.py'))})
    return plan,result

def worker(config,record,folder):
    import torch
    torch.set_num_threads(1)
    # Each native series uses fresh policy/tracker instances and the original
    # official BO3 interpreter. Both learned policies share the same expanded
    # feature package; the migrated parent is a new-stage anchor.
    make=evaluate.load_official(folder,'-'+str(os.getpid()))
    row=evaluate.play_series(make,{**config,'reference':record['spec'],'cell_id':record['policy_id']},record['series_id'],folder)
    row.update(policy_id=record['policy_id'],deck_sha256=record['deck_sha256'],archetype=record['archetype'],runtime_platform=sys.platform)
    atomic_json(Path(folder)/'results'/f'{record["series_id"]:05d}.json',row)
    return row

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--workers',type=int,choices=[1,2,4],default=4);a=p.parse_args();run=ROOT/'runs'/a.run
    plan,policies=prepare();target=FOLDER/'native-development-v1';target.mkdir(exist_ok=True)
    anchor=read_json(ROOT/'agents/learned/pb2-shared-support-v1/spec.json')
    config={'candidate':anchor,'policy_seed':2026111110,'workers':a.workers,'save_all_replays':True,
        'environment_seed_exposed':False,'paired_environment_replay_claimed':False}
    schedule=[]
    for item in policies:
        for local in range(plan['BO3_per_policy']):schedule.append({**item,'series_id':len(schedule),'local_series':local})
    path=target/'FROZEN_BOUND_SCHEDULE.json';identity={'plan':ref(FOLDER/'FROZEN_NATIVE_DEVELOPMENT_PLAN.json'),'anchor':ref(ROOT/'agents/learned/pb2-shared-support-v1/spec.json'),'policies':[{k:x[k] for k in ['policy_id','deck_sha256','archetype','spec_ref','model_or_code']} for x in policies],'series_count':len(schedule)}
    if path.exists():
        if read_json(path)!=identity:raise ValueError('Do not change an incomplete development panel or its models')
    else:atomic_json(path,identity)
    rows=evaluate.recover_rows(target)
    for row in rows:
        record=schedule[row['series_id']]
        row.update(policy_id=record['policy_id'],deck_sha256=record['deck_sha256'],archetype=record['archetype'])
    done={r['series_id'] for r in rows};todo=iter(r for r in schedule if r['series_id'] not in done);deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    def report():
        cells={};coverage=read_json(ROOT/'research/autonomy/proposals/PB2-coverage-expansion-20261111/COVERAGE_WITH_SUPPLEMENT.json')
        bydeck={d['deck_sha256']:d for d in coverage['decks']};legal=set()
        for item in policies:
            cell=[r for r in rows if r['policy_id']==item['policy_id']];stats=evaluate.summarize(cell)
            stats['scope']='Official CABT BO3 callable development harness; actual runtime platform recorded per new row; not independent strength proof'
            reliable=len(cell)==plan['BO3_per_policy'] and not any(r['result']=='error' or r['policy_invalid_count'] or r['internal_random_fallback_count'] for r in cell)
            if reliable:legal.add(item['deck_sha256'])
            cells[item['policy_id']]={**stats,'deck_sha256':item['deck_sha256'],'archetype':item['archetype'],'legal_native_coverage_complete':reliable,
                'observed_opponent_score':sum(r['result']=='loss' or .5*(r['result']=='draw') for r in cell)/len(cell) if cell else None,
                'small_development_sample_not_independent_strength_proof':True}
        result={'at':utcnow(),'complete':len(rows)==len(schedule),'series_returned':len(rows),'series_target':len(schedule),'cells':cells,
            'interactive_exact_decks_with_all_required_native_games_reliable':len(legal),
            'old_sample_interactive_coverage':sum(bydeck[k]['old_sample_appearances'] for k in legal)/7998,
            'recent_sample_interactive_coverage':sum(bydeck[k]['recent_supplement_appearances'] for k in legal)/800,
            'distinct_adapted_model_weights':1,'distinct_reused_public_rule_sources':1,'policy_deck_combinations':len(policies),
            'purpose':'Development: exact-deck legality, preliminary difficulty, policy choice before main scientific freeze. No test inputs or strength promotion.',
            'whole_BO3_results_failures_and_seat_assignment_retained':True,'model_or_optimizer_updates':0,'original500_test_unopened':True}
        atomic_json(target/'metrics.json',result);atomic_json(run/'metrics.json',result)
    pending=set()
    with ProcessPoolExecutor(max_workers=a.workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        for _ in range(a.workers):
            record=next(todo,None)
            if record:pending.add(pool.submit(worker,config,record,str(target)))
        while pending:
            finished,pending=wait(pending,timeout=1,return_when=FIRST_COMPLETED)
            for future in finished:
                row=future.result();rows.append(row);append_series(target/'series.jsonl',row);report()
                if time.time()<deadline-60:
                    record=next(todo,None)
                    if record:pending.add(pool.submit(worker,config,record,str(target)))
    report();print({'series_returned':len(rows),'target':len(schedule),'metrics':ref(target/'metrics.json')},flush=True)

if __name__=='__main__':main()
