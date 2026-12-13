"""DM5 native BO3 slots, with no results-dependent substitution or opponent selection."""
from dm5_models import *
import gzip
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
F=M/'formal'
def counts(rows):
    n=len(rows);w,d,l=[sum(row['outcome']==k for row in rows) for k in ['win','draw','loss']]
    check(n and w+d+l==n,'invalid BO3')
    return dict(BO3=n,wins=w,losses=l,draws=d,strict=w/n,score=(w+d/2)/n)
def ci(values):return np.quantile(values,[.025,.975]).tolist()
def bootstrap(stats,rng):
    n=stats['BO3'];p=np.array([stats['wins'],stats['draws'],stats['losses']])/n
    # Multinomial counts are the exact law of resampling independent whole BO3 with replacement.
    samples=rng.multinomial(n,p,size=20000)
    return np.stack((samples[:,0]/n,(samples[:,0]+.5*samples[:,1])/n))
def startup(folder,actors,opponents):
    import torch
    from ptcg_lab.evaluate import load_official
    torch.set_num_threads(1)
    global WORK
    WORK=(Path(folder),actors,opponents,load_official(folder,suffix=f'-{os.getpid()}'),{})
def policy(spec,seat,seed,cache):
    from dm2_evaluate import actor_for
    key=canon([spec['id'],spec['model_sha256'],spec['exact_deck_sha256'],spec['files'],spec['model_extensions'],spec['path']])
    actor=actor_for(dict(actor=spec,deck_sha256=spec['exact_deck_sha256'],energy=False),seat,seed+seat,None,None)
    if key in cache:actor.model,actor.features=cache[key]
    actor.dm5_key=key
    return actor
def setup(path,main):
    # Only public turn, attack, board identity and remaining prize counts are read.
    visual=json.load(gzip.open(path,'rt',encoding='utf-8'))['steps'][0][0]['visualize']
    results=[]
    def empty():return [dict(turns=0,attacks=0,developed=False,main_attacks=0) for _ in range(2)]
    out=empty();active=None
    for frame in visual:
        current=frame['current']
        for log in frame['logs']:
            if log['type']=='TurnStart':
                active=log['playerIndex'];out[active]['turns']+=1
            if log['type']=='Attack':
                row=out[log['playerIndex']];row['attacks']+=1
                row['main_attacks']+=int(log['cardId'] in main)
        for i,player in enumerate(current['players']):
            if out[i]['turns']<=3 and (out[i]['turns']<3 or active==i):
                if any(field['id'] in main for field in player['active']+player['bench']):out[i]['developed']=True
        if current['result']>=0:
            for i,player in enumerate(current['players']):out[i]['prizes']=6-len(player['prize'])
            results.append(out);out=empty();active=None
    return results
MAIN={'6237e143a5c3':[121,326,272],'deffb774eab7':[849,861],'27d93fec501f':[272,96,108,756]}
def evaluate(task):
    from ptcg_lab.direct_hand_agent import DirectHandOpponent
    from ptcg_lab.evaluate import play_series
    folder,actors,opponents,engine,cache=WORK
    uid=task['id'];seat=task['seat'];panel=task['panel'];seed=task['policy_seed']
    check(seat==uid%2,'physical seat')
    accepted=folder/'accepted'/f'{uid}.json'
    if accepted.exists():
        row=load(accepted);check(row['task']==task,'resumed slot');verify(row['series']);verify(row['replay'])
        return row
    if time.time()+180>=float(os.environ['DM3_CPU_DEADLINE']):raise TimeoutError('Insufficient time for a fresh BO3')
    check(shutil.disk_usage(ROOT).free>=20*GIB+256*2**20,'disk reserve')
    first=folder/'started'/f'{uid}.json';result=folder/'results'/f'{uid}.json';replay=folder/f'episode-{uid}.json.gz'
    candidate=actors[task['arm']];opponent=opponents[task['opponent']]
    if first.exists():check(result.exists() and load(first)['task']==task,'reconcile any interrupted slot before further use')
    else:put(first,dict(task=task,pid=os.getpid(),at=utcnow()))
    if not result.exists():
        actor=policy(candidate,seat,seed,cache)
        isolated=panel=='C' or opponent['kind']!='zone_memory_rl'
        other=None if isolated else policy(opponent,1-seat,seed,cache)
        cfg=dict(candidate=candidate,reference=opponent,policy_seed=seed-2*uid,cell_id=task['opponent'],PF1_stream_replay=True,save_all_replays=True)
        doc=play_series(engine,cfg,uid,folder,candidate_factory=lambda *_:actor,
                 reference_factory=DirectHandOpponent if isolated else lambda *_:other)
        for obj in [actor,other]:
            if obj is not None and obj.model is not None:cache.setdefault(obj.dm5_key,(obj.model,obj.features))
    else:doc=load(result)
    actor,other=doc['identities'][seat],doc['identities'][1-seat]
    check(doc['statuses']==['DONE','DONE'] and not any(doc[k] for k in ('error','internal_random_fallback_count','policy_invalid_count'))
        and len(doc['games']) in (2,3) and doc['result'] in ('win','draw','loss') and doc['candidate_seat']==seat
        and doc['series_id']==uid and doc['cell_id']==task['opponent'],'native failure '+str(uid))
    check(actor['id']==task['arm'] and actor['model_sha256']==candidate['model_sha256'] and not actor['energy_rule']
        and actor['exact_deck_sha256']==candidate['exact_deck_sha256'] and other['id']==opponent['id']
        and (not opponent.get('model_sha256') or other.get('model_sha256')==opponent['model_sha256'])
        and (not other.get('deck_sha256') or other['deck_sha256']==opponent['files']['deck.csv'])
        and (not other.get('exact_deck_sha256') or other['exact_deck_sha256']==opponent['exact_deck_sha256'])
        and (not other.get('code_sha256') or other['code_sha256']==opponent['files']['main.py']),'policy identity '+str(uid))
    row=dict(task=task,outcome=doc['result'],series=ref(result),replay=ref(replay),
             framework_round_seconds=max(doc['framework_round_seconds_max_observed'].values(),default=0))
    if panel=='G':
        check(candidate['exact_deck_sha256']==opponent['exact_deck_sha256'] and other['model_sha256']==SHARED,'same deck gate')
        row['games']=setup(replay,MAIN[task['opponent_prefix']])
        check(len(row['games'])==len(doc['games']),'per-game tally')
    put(accepted,row)
    return row
def grid(tasks,actors,opponents,folder,workers):
    check(1<=workers<=load(PP)['execution']['cpu_workers_max'] and (len(set(t['id'] for t in tasks))==len(tasks)),'worker ceiling or schedule')
    target=folder/'RESULT_INDEX.json';folder.mkdir(exist_ok=True,parents=True)
    for name in ['started','results','accepted']:(folder/name).mkdir(exist_ok=True)
    began=time.monotonic()
    if not target.exists():
        rows=[]
        # Bound in-flight work. A failed slot stops new admissions, nothing is replaced.
        with ProcessPoolExecutor(max_workers=workers,initializer=startup,initargs=(str(folder),actors,opponents)) as pool:
            pending={};n=0
            try:
                for i,task in enumerate(tasks):
                    while n<min(i+workers*3,len(tasks)):
                        pending[n]=pool.submit(evaluate,tasks[n]);n+=1
                    answer=pending.pop(i).result()
                    check(answer['task']==task,'slot identity');rows.append(answer)
                    if (i+1)%24==0 or i+1==len(tasks):
                        progress=dict(at=utcnow(),complete=i+1,planned=len(tasks),elapsed=time.monotonic()-began,workers=workers)
                        save(folder/'PROGRESS.json',progress)
                        if (i+1)%300==0 or i+1==len(tasks):print(folder.name,progress,flush=True)
            except BaseException as ex:
                for f in pending.values():f.cancel()
                put(folder/f'FAILURE-{time.time_ns()}.json',dict(at=utcnow(),task=task,exception=repr(ex)))
                raise
        put(target,rows)
    rows=load(target)
    check([r['task'] for r in rows]==tasks,'no omitted or extra games')
    for row in rows:verify(row['series']);verify(row['replay'])
    return rows
def admission(h,rows):
    data=load(verify(h['BC_report']));out={}
    rng=np.random.default_rng(2026121255)
    for key,name in GROUPS.items():
        sub=[r for r in rows if r['task']['arm']==name]
        split=[[r for r in sub if r['task']['seat']==i] for i in range(2)]
        check([len(r) for r in split]==[100,100],'gates')
        stats=counts(sub);cells=[counts(r) for r in split]
        w,s=np.mean([bootstrap(v,rng) for v in cells],axis=0)
        by_actor={}
        for index,role in enumerate(['specialist','shared']):
            games=[game[r['task']['seat']^index] for r in sub for game in r['games']]
            by_actor[role]=dict(games=len(games),**{k:sum(g[k] for g in games)/len(games) for k in ('prizes','attacks','main_attacks','developed','turns')})
        admit=bool(data[key]['improved'] and stats['score']>=.45)
        out[key]=dict(**stats,name=name,by_seat=cells,strict_CI=ci(w),score_CI=ci(s),supports_improvement=ci(s)[0]>.5,
           averages_per_game=by_actor,principal_attacker_ids=MAIN[key],development='Any in play through third own turn, inclusive of initial board. All complete games including early ends.',
           at_least_50=stats['score']>=.5,at_least_55=stats['score']>=.55,admit=admit,NLL_improved=data[key]['improved'],
           replacement_if_rejected=None if admit else 'dm3-v2-'+key,zero_illegal_crash_timeout_random_fallback=True,
           report=h['BC_report'],schedule=h['schedule'],matches=h['indices']['G'],model=data[key]['model_sha256'])
    h['admission']=locked('SPECIALIST_ADMISSION.json',out)
    leagues(h)
    print([(k,x['score'],x['score_CI'],x['admit']) for k,x in out.items()],flush=True)
def evaluate_panel(s,h,panel,workers):
    schedule=load(verify(h['schedule']));plan=load(verify(h['protocol']))
    ab=load(verify(h['original_AB']));actors={};opponents={}
    if panel=='G':
        check(all(key in h['finished'] for key in GROUPS) and not h.get('leagues'),'sealed BC required')
        actors={spec['id']:spec for spec in specialists(s,h).values()}
        opponents={ab['A'][key]['id']:bind(ab['A'][key]) for key in GROUPS}
    else:
        check('A' in h['finished'] and 'B' in h['finished'] and load(verify(h['baseline_parity']))['exact'],'both terminal cold and incumbent parity required')
        baseline=load(DM4/'spec.json');check(baseline['model_sha256']==MODEL,'incumbent')
        actors={ARMS[0]:bind({**baseline,'id':ARMS[0]})}
        for k in ('A','B'):
            spec=export(s,h,k);actors[spec['id']]=spec
        if panel in 'AB':opponents={o['id']:bind(o) for o in ab[panel].values()}
        if panel=='C':
            for entry in load(verify(h['frozen_C']))['opponents']:
                for dep in entry['inference_dependencies']:verify(dep)
                opponents[entry['id']]=bind({**entry['spec'],'files':entry['files']})
        if panel in 'DE':opponents=actors
    folder=F/panel
    rows=grid(schedule[panel],actors,opponents,folder,workers)
    h.setdefault('indices',{})[panel]=ref(folder/'RESULT_INDEX.json')
    if panel=='G':admission(h,rows)
    else:h['status']='panels_complete' if set('ABCDE')<=set(h['indices']) else 'evaluating'
def run(panels,workers=10):
    for panel in panels:
        check(panel in 'GABCDE','phase')
        if panel in phase(load(SP)).get('indices',{}) and (panel!='G' or phase(load(SP)).get('leagues')):continue
        controlled('panel-'+panel,'evaluation',5400 if panel=='G' else 18000,
            {'G':1.5,'A':3,'B':2.5,'C':5,'D':3,'E':1.5}[panel],lambda s,h:evaluate_panel(s,h,panel,workers))
if __name__=='__main__':run(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 10)
