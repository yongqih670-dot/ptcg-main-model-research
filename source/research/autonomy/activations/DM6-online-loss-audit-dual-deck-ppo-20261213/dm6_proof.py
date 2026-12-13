"""Offline terminal certificates only. Inputs limited to DM4 acting seat and its deck."""
from dm6_base import *
sys.path.insert(0,str(ROOT/'scripts'))
from pb2_d_lethal_prove import NativeAudit,origin_at,descriptor,COIN
from pb2_d_lethal_verify import compare_tree,action_map
from ptcg_lab.agents import validate_action
from itertools import permutations
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip,math
PB=M.parent/'PB2-D-missed-lethal-20261208'
HS=M.parent/'HS2-scale-prediction-20261116'/'search/native-S2/SEARCH_COMPARISON_RESULTS.json'
OUT=M/'proofs'
def freeze():
    with exclusive(LOCK):
        s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
        check(h['status']=='online_sealed','loss audit first')
        q=load(PB/'CENSUS_VERIFIED_CASES_RECEIPT.json')
        lib=verify(q['engine']);off=verify(q['official_engine']);verify(q['verifier'])
        hs=load(HS);check([hs['summaries'][k]['wins'] for k in ('S0','S1','S2')]==[304,62,57],'historical results')
        check(digest(DM4/'model.pt')==MODEL and deck_hash(deck(DM4/'deck.csv'))==D1,'D1')
        setup=dict(at=utcnow(),loss=h['loss_analysis'],report=h['loss_report'],manifest=h['manifest'],source=h['online_facts'],code=ref(Path(__file__)),
              inputs=[ref(x) for x in (PB/'STAGE_REPORT.md',PB/'CENSUS_VERIFIED_CASES_RECEIPT.json',ROOT/'scripts/pb2_d_lethal_prove.py',ROOT/'scripts/pb2_d_lethal_verify.py',ROOT/'ptcg_lab/pb2_d_lethal_native.cpp',HS)],
              guarded=ref(lib),official=ref(off),max_native_depth=28,root_budget={'late':[960,0.45],'other':[384,0.22]},verification_seconds_per_certificate=3.0,per_root_unit='native calls, seconds for discovery including root reconstruction; separate bounded independent verification',
              scope='All exact DM4 public BO3. Every own-turn main menu or damage-counter prompt. No high-prize cutoff. Reverse step within each turn (later factual public observations have their own time origin). Stop turn at first independently verified terminal certificate. Never use a later prompt to choose a move from an earlier one. Remaining prompts in proved turns not needed.',
              search='Fixed legal type order and depth-first enumeration of ordered selections. Explicit unsearched subtree is unresolved. No value, fallback, unknown cards or opponent deck used. Stop at turn end. Include attacks, supporter, abilities incl. Munkidori, evolution, attachment, retreat, follow-up counters. D1 contains no Duskull/Dusclops/Dusknoir.',
              safety='Reject hidden dependencies or unenumerated randomness. Universal manual coin or opponent choices only with public options and complete proof, same own policy for indistinguishable histories. Recheck guard and original SDK with placeholder 1 and 167. Placeholders are not sampled worlds.',
              BO3_denominator='Complete public BO3, also conditional on native-matched source. Nonexclusive events, source deduplication, 95% Wilson intervals on observed fractions only. No full-BO3 causal claim.',training=False,intervention=False)
        h['proof_plan']=put(M/'TACTICAL_PROTOCOL.json',setup);h['status']='tactics_frozen'
        publish(s,'Run only same-turn native proof and independent verification, no training.')
def order(obs,i):
    c=obs['current'];sel=obs['select'];o=sel['option'][i];typ=o['type']
    if sel['context']!=0:return (0,i)
    me=c['players'][c['yourIndex']];cid=None
    if typ==7:cid=me['hand'][o['index']]['id']
    if typ==10 and o.get('area') in (4,5):cid=me['active' if o['area']==4 else 'bench'][o['index']]['id']
    if typ==13:return (0,i)
    if cid in (112,132,133):return (1,i)
    if cid==1182:return (2,i)
    return ({9:3,8:4,12:5,10:6,7:7,14:9}.get(typ,8),i)
def options(obs,univ=False):
    sel=obs['select'];n=len(sel['option'])
    if sel['context']==0 and not univ:
        if sel['minCount']!=1 or sel['maxCount']!=1:raise ValueError('main arity')
        for i in sorted(range(n),key=lambda i:order(obs,i)):yield [i]
    else:
        for count in range(sel['minCount'],sel['maxCount']+1):
            for p in permutations(range(n),count):yield list(p)
def digest_view(obs):
    src={k:obs.get(k) for k in ('current','select','logs')}
    return hashlib.sha256(json.dumps(src,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def universal_reason(obs,seat):
    s=obs['select']
    if s['context']==COIN:
        if not (s['minCount']==s['maxCount']==1 and sorted(i['type'] for i in s['option'])==[1,2]):raise ValueError('coin')
        return 'coin'
    if obs['current']['yourIndex']==seat:return None
    if s['context']==0 or any(o['type']!=3 or o.get('area') not in (4,5) for o in s['option']):raise ValueError('nonpublic_reply')
    return 'opponent_choice'
class Proof:
    def __init__(self,seat,turn,limit,seconds,depth):
        self.seat=seat;self.turn=turn;self.limit=limit;self.deadline=time.monotonic()+seconds
        self.depth=depth;self.issues=Counter();self.calls=0;self.kinds=Counter()
    def unknown(self,reason):
        self.issues[reason]+=1
        return None,None
    def solve(self,node,d,cap,attacked=False):
        if d>=self.depth:return self.unknown('depth')
        obs=node['observation'];sel=obs.get('select')
        if sel is None:return self.unknown('missing_menu')
        try:uni=universal_reason(obs,self.seat)
        except ValueError as ex:return self.unknown(str(ex))
        vis=digest_view(obs) if not uni else None
        if not uni and sel['context']==0 and attacked:return self.unknown('after_attack_main')
        branches=[];unclear=False;visited=False
        for a in options(obs,bool(uni)):
            visited=True
            if time.monotonic()>=self.deadline:return self.unknown('time')
            if self.calls>=cap:return self.unknown('nodes' if cap==self.limit else 'subtree_limit')
            self.calls+=1;new_attack=attacked
            if sel['context']==0:
                typ=sel['option'][a[0]]['type'];self.kinds[str(typ)]+=1
                new_attack|=typ==13
                # Bound any one prep subtree, so alternate legal orders also get examined.
                sub=min(cap,self.calls+(210 if typ==13 else 100)) if d==0 else cap
            else:sub=cap
            try:
                nxt,issue,ended=ENG.guarded_step(node,a)
                child=nxt['observation'];cur=child['current']
            except (ValueError,IndexError,KeyError,TypeError):
                if uni:return self.unknown('native_transition')
                self.issues['native_transition']+=1;unclear=True;continue
            term=None;subtree=None
            if issue:
                self.issues[issue[0]]+=1;ok=None
            elif ended or cur['turn']!=self.turn or any(q.get('type')==3 for q in child.get('logs') or []):
                ok=False
            elif cur['result']>=0:
                ok=cur['result']==self.seat
                if ok:term=dict(winner=cur['result'],turn=cur['turn'],prizes=[len(p['prize']) for p in cur['players']])
            else:ok,subtree=self.solve(nxt,d+1,sub,new_attack)
            if ok is not True:
                if uni:return ok,None
                unclear|=ok is None;continue
            edge=dict(actor=obs['current']['yourIndex'],context=sel['context'],action=a,options=[sel['option'][i] for i in a],visible=vis)
            if term is not None:edge['terminal']=term
            else:edge['next']=subtree
            if not uni:return True,edge
            branches.append(edge)
        if not visited:return self.unknown('empty_menu')
        if uni:return True,dict(all=branches,reason=uni)
        return (None,None) if unclear else (False,None)
def verify_strategy(tree,seat,clock,node,seen,history=()):
    if time.monotonic()>clock:raise TimeoutError
    obs=node['observation'];sel=obs['select'];why=universal_reason(obs,seat)
    check(why==tree.get('reason'),'wrong universal node')
    if why:
        actual=[e['action'] for e in tree['all']]
        from itertools import islice
        check(actual==list(islice(options(obs,True),len(actual)+1)),'not all replies')
        edges=tree['all']
    else:
        trace=history+(digest_view(obs),)
        check(seen.setdefault(trace,tree['action'])==tree['action'],'clairvoyant policy')
        history=trace+(tuple(tree['action']),);edges=[tree]
    for e in edges:
        validate_action(obs,e['action']);check(e['options']==[sel['option'][i] for i in e['action']],'action changed')
        child,issue,ended=ENG.guarded_step(node,e['action'])
        cur=child['observation']['current']
        check(not issue and not ended and cur['turn']==obs['current']['turn'] and not any(x.get('type')==3 for x in child['observation'].get('logs') or []),'turn or hidden issue')
        if 'terminal' in e:check(cur['result']==seat==e['terminal']['winner'],'false terminal')
        else:
            check(cur['result']<0,'nonterminal')
            verify_strategy(e['next'],seat,clock,child,seen,history)
def checktree(view,token,tree,seat):
    end=time.monotonic()+PLAN['verification_seconds_per_certificate'];counts=Counter()
    for place in (1,167):
        try:
            root=ENG.root(token,view,CARDS,place)
            verify_strategy(tree,seat,end,root,{})
            ENG.end();a=ENG.root(token,view,CARDS,place);b=ORIG.root(token,view,CARDS,place)
            counts.update(compare_tree(ENG,ORIG,a,b,view,tree))
            if time.monotonic()>end:raise TimeoutError
        finally:ENG.end();ORIG.end()
    check(counts['terminal_leaves']>=2,'no terminal')
    return dict(counts)
def difference(tree,steps,sid,seat,game,turn):
    # Factual trace is consulted only after the independent native proof.
    for j in range(sid,len(steps)-1):
        pair=steps[j];actor=tree['all'][0]['actor'] if 'all' in tree else tree['actor']
        if pair[actor]['status']!='ACTIVE':return dict(step=j,kind='first_unaligned_prompt')
        o=pair[actor]['observation'];c=o['current'];s=o['select']
        if not c or (c['round'],c['turn'])!=(game,turn):return dict(step=j,kind='factual_turn_ended')
        action=steps[j+1][actor]['action'];action=action['action'] if isinstance(action,dict) else action
        selected=[s['option'][n] for n in action]
        if 'all' in tree:
            matches=[e for e in tree['all'] if e['context']==s['context'] and e['options']==selected]
            if len(matches)!=1:return dict(step=j,kind='universal_factual_unaligned')
            tree=matches[0]
        if tree['context']!=s['context'] or tree['options']!=selected:
            return dict(step=j,kind='actual_vs_certificate',actor=actor,actual=action,selected=selected,proof=tree['action'],proof_options=tree['options'],context=s['context'])
        if 'terminal' in tree:return None
        tree=tree['next']
    return None
def setup(link):
    global PLAN,ENG,ORIG,CARDS
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    PLAN=load(verify(link));ENG=NativeAudit(verify(PLAN['guarded']));ORIG=NativeAudit(verify(PLAN['official']))
    CARDS=deck(DM4/'deck.csv')
    check(ENG.guarded and not ORIG.guarded and deck_hash(CARDS)==D1,'engine/bundle')
def root_check(episode,step,seat,game,turn):
    view,token=origin_at(episode,seat,step);me=view['current']['players'][seat]
    left=len(me['prize']);limit,seconds=PLAN['root_budget']['late' if left<=2 else 'other']
    start=time.monotonic();solver=Proof(seat,turn,limit,seconds,PLAN['max_native_depth'])
    r=dict(step=step,remaining=left,context=view['select']['context'],status='unknown',matched=False,turn=turn,game=game,token=bool(token))
    if not token:r['reason']='missing_token';return r
    try:
        try:
            node=ENG.root(token,view,CARDS,1)
            check(node['observation']['current']['turn']==turn,'turn')
            r['matched']=True
            ok,tree=solver.solve(node,0,limit)
        finally:ENG.end()
        r.update(reasons=dict(solver.issues),calls=solver.calls,kinds=dict(solver.kinds),elapsed=time.monotonic()-start)
        if ok:
            verification=checktree(view,token,tree,seat)
            diff=difference(tree,episode['steps'],step,seat,game,turn)
            r.update(status='proved',tree=tree,independent=verification,first_difference=diff,view_sha=digest_view(view))
        elif ok is False:r['status']='no_line_in_scope'
    except (ValueError,IndexError,KeyError,TypeError,TimeoutError,OverflowError) as ex:
        r.update(reason=('verification_or_transition' if r['matched'] else 'root')+'_'+type(ex).__name__,diagnosis=str(ex)[:155],calls=solver.calls)
    return r
def series(link):
    path=verify(link);facts=load(path);row=facts['row'];eid=row['id'];seat=row['seat']
    dest=OUT/(str(eid)+'.json')
    if dest.exists():
        check(load(dest)['input']==link,'input changed');return ref(dest)
    start=time.process_time()
    dl=load(verify(facts['receipt']));f=M/dl['compressed'];check(digest(f)==dl['sha256'],'bytes')
    raw=gzip.decompress(f.read_bytes());check(hashlib.sha256(raw).hexdigest()==dl['raw_sha256'],'original')
    episode=json.loads(raw);del raw
    check(episode['info']['EpisodeId']==eid and row['agents'][seat]['submissionId']==DSID,'identity')
    windows={};tokens=0;allturns=set()
    for j,pair in enumerate(episode['steps'][:-1]):
        if pair[seat]['status']!='ACTIVE':continue
        o=pair[seat]['observation'];c=o.get('current');sel=o.get('select')
        if not c or not sel or c['turn']<=0 or (c['firstPlayer']+c['turn']-1)%2!=seat:continue
        check(c['yourIndex']==seat,'seat')
        t,g=c['turn'],c['round'];allturns.add((g,t))
        if sel['context'] not in (0,14,15):continue
        windows.setdefault((g,t),[]).append(j);tokens+=int(bool(o.get('search_begin_input')))
    results=[]
    for (g,t),steps in windows.items():
        if time.time()+15>float(os.environ['DM3_CPU_DEADLINE']):return None
        actual=facts['games'][g-1];same=actual['winner']==seat and actual['turn']==t and actual['same_turn_at_terminal']
        factual='won_same' if same else 'won_later' if actual['winner']==seat else 'lost_game' if actual['winner']==1-seat else 'draw'
        r=dict(game=g,turn=t,eligible=len(steps),factual=factual,BO3_lost=row['reward']<0,roots=[],min_prizes=min(len(episode['steps'][j][seat]['observation']['current']['players'][seat]['prize']) for j in steps))
        for step in reversed(steps):
            z=root_check(episode,step,seat,g,t)
            if z['status']=='proved' and not same and not z.get('first_difference'):
                z.update(status='unknown',reason='cannot_reconcile_actual_terminal')
            r['roots'].append(z)
            if z['status']=='proved':break
        r['status']='proved' if r['roots'][-1]['status']=='proved' else ('unknown' if any(a['status']=='unknown' for a in r['roots']) else 'no_line_in_scope')
        results.append(r)
    return put(dest,dict(input=link,episode=eid,reward=row['reward'],seat=seat,actor_turns=len(allturns),windows=results,tokens=tokens,cpu_seconds=time.process_time()-start))
def audit(s,h):
    check(h['status']=='tactics_frozen','not frozen')
    plan=load(verify(h['proof_plan']));check(verify(plan['code'])==Path(__file__),'frozen solver')
    entries=load(verify(plan['source']))['traces']
    OUT.mkdir(exist_ok=True)
    refs=[]
    with ProcessPoolExecutor(max_workers=4,initializer=setup,initargs=(h['proof_plan'],)) as p:
        for i in range(0,len(entries),4):
            if time.time()+120>float(os.environ['DM3_CPU_DEADLINE']):break
            refs.extend(t for t in p.map(series,entries[i:i+4]) if t)
            if i%16==0:print('proof progress',len(refs),len(entries),flush=True)
    if len(refs)==len(entries):
        h['certificates']=put(M/'PROOF_INDEX.json',dict(sources=refs,protocol=h['proof_plan'],at=utcnow()))
        h['status']='proofs_ready'
    print(len(refs),len(entries))
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='audit':
        from dm6_local import controlled
        controlled('tactics','engineering',3600,.9,audit)
