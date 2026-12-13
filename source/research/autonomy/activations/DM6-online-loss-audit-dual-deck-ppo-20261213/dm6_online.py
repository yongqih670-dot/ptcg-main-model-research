"""Reconcile the signed-in team's official public records, not a source of training data."""
from dm6_local import *
from dm6_snapshot import seats,record
from collections import Counter,defaultdict
import gzip,tempfile,statistics,math
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,str(DM1))
from dm1_meta import label
from ptcg_lab.agents import validate_action
from dm2_release_validate import PackagedActor,materialize_package
from dm5_release import module
METADATA=ROOT/'ptcg_lab/public_cg/metadata.json'
META={x['cardId']:x for x in load(METADATA)['cards']}
SUPPORT={i for i,c in META.items() if c['cardType']==3}
TRACE=OL/'facts'
def raw_episode(row):
    dl=OL/'replays'/str(row['id'])/'download.json'
    check(dl.is_file(),'not downloaded')
    evidence=load(dl)
    check(evidence['success'] and evidence['episode_id']==row['id'] and evidence['submission_id']==DSID,'receipt')
    file=M/evidence['compressed']
    check(file.resolve().is_relative_to(dl.parent) and digest(file)==evidence['sha256'],'compressed bytes')
    b=gzip.decompress(file.read_bytes());check(hashlib.sha256(b).hexdigest()==evidence['raw_sha256'],'raw bytes')
    return json.loads(b),ref(dl)
def act(pair,seat):
    action=pair[seat]['action']
    return action['action'] if isinstance(action,dict) else action
def verify_source(x,row):
    me=row['seat'];info=x['info'];steps=x['steps']
    check(info['EpisodeId']==row['id'] and all(a.get('index',0)==i for i,a in enumerate(row['agents'])) and row['agents'][me]['submissionId']==DSID,'episode seat')
    check(x['configuration']['bo']==3 and x['configuration']['version']==2 and x['name']=='cabt','engine')
    check(x['statuses']==['DONE','DONE']==[n['status'] for n in steps[-1]] and x['rewards']==[a.get('reward',0) for a in row['agents']],'terminal metadata')
    check(act(steps[1],me)==deck(DM4/'deck.csv'),'learner deck order')
    visual=steps[0][0]['visualize']
    # Derive small game index from successive Result events. The spectator round field is not authoritative.
    terms=[v['current'] for v in visual if v['current']['result']>=0]
    check(len(terms) in (2,3),'terminal count')
    c=Counter(t['result'] for t in terms);net=c[me]-c[1-me]
    check((net>0)-(net<0)==row['reward'],'BO3 result')
    return terms
def identify(x,row):
    # The official protocol's opening action is an explicit submitted list. For grouping only.
    opp=act(x['steps'][1],1-row['seat'])
    if not(isinstance(opp,list) and len(opp)==60 and all(type(c)==int and c in META for c in opp)):
        return dict(verified=False,archetype='未知')
    try:kind=label(opp,META)[1]
    except ValueError:
        ids={META[k]['name'] for k in opp}
        kind=next((n for n in ('Crustle','Mega Froslass ex','Kyurem','Slowking','Hydrapple ex','Blaziken ex','Lillie’s Clefairy ex') if n in ids),None)
        if kind is None:
            active=Counter(META[i]['name'] for i in opp if META[i]['ex'] or META[i]['megaEx'])
            kind='其他·'+(active.most_common(1)[0][0] if active else '未分型')
    return dict(verified=True,archetype=kind,hash=deck_hash(opp),submission_order=hashlib.sha256(json.dumps(opp,separators=(',',':')).encode()).hexdigest(),source='steps[1][other].action',key_ids=sorted(set(k for k in opp if META[k]['ex'] or META[k]['megaEx'])))
def public_games(visual,seat,terms):
    enemy=1-seat;games=[];frames=[]
    for frame in visual:
        frames.append(frame)
        if frame['current']['result']<0:continue
        terminal=frame['current'];round_id=len(games)+1;first=terminal['firstPlayer']
        check(first in (0,1),'first player')
        g=dict(game=round_id,first=first,starts=first==seat,winner=terminal['result'],turn=terminal['turn'],my_turns=0,
               evolution=[],support=[],attaches=[],attacks=[],swaps=[],board3=[],dive=[],prize_events=[],first_prize=None,first_main=None,first_foe_attack=None,
               late_exposed=[],wall=False,opponent_early=[],max_dragon_energy=0,prizes_left=None,first_stage={},exposure_eligible=False,window=[],main_choices=[])
        current_side=None;active_dive=None;prior=(6,6);oldwall=False;ended=set();prev=None;seen=set();other_seen=set()
        for f in frames:
            cur=f['current'];turn=cur['turn'];me=cur['players'][seat];other=cur['players'][enemy]
            if turn<1:continue
            for log in f['logs']:
                typ=log['type'];who=log.get('playerIndex');card=log.get('cardId')
                if typ=='TurnStart':
                    current_side=who;active_dive=None
                    if who==seat:
                        g['my_turns']+=1
                        g['window'].append(dict(own=g['my_turns'],turn=turn,prizes=list(prior),support=[],dive=False,attack=False,next_prizes=None))
                own=g['my_turns']
                if who==seat:
                    if typ=='Evolve':g['evolution'].append([own,log.get('cardIdTarget'),card])
                    if typ=='Attach':g['attaches'].append([own,card,log.get('cardIdTarget')])
                    if typ=='Switch':g['swaps'].append([own,log.get('cardIdActive'),log.get('cardIdBench')])
                    if typ=='Play' and card in SUPPORT:
                        g['support'].append([own,card])
                        if current_side==seat and g['window']:g['window'][-1]['support'].append(card)
                    if typ=='Attack':
                        aid=log['attackId'];g['attacks'].append([own,card,aid,oldwall])
                        if g['window']:g['window'][-1]['attack']=True
                        if card==121 and aid==154:
                            if g['first_main'] is None:g['first_main']=own
                            if g['window']:g['window'][-1]['dive']=True
                            active_dive=dict(own=own,targets={});g['dive'].append(active_dive)
                if who==enemy and typ=='Attack' and g['first_foe_attack'] is None:g['first_foe_attack']=turn
                if who==enemy and typ=='HpChange' and log.get('putDamageCounter') and log.get('value',0)<0 and current_side==seat and active_dive is not None:
                    key=str(card)+'@'+str(log.get('serial'));a=active_dive['targets'];a[key]=a.get(key,0)+abs(log['value'])//10
                if typ=='TurnEnd':
                    ended.add((current_side,own));active_dive=None
                if typ=='Result':g['terminal_reason']=log.get('reason')
            if turn>0 and current_side is not None:check((first+turn-1)%2==current_side or cur['result']>=0,'turn first disagreement')
            now=(len(me['prize']),len(other['prize']))
            if now!=prior:
                g['prize_events'].append([turn,g['my_turns'],*prior,*now])
                if g['first_prize'] is None and now[0]<prior[0]:g['first_prize']=g['my_turns']
                prior=now
            if g['window']:g['window'][-1]['next_prizes']=list(now)
            mine=me['active']+me['bench']
            for p0 in mine:
                if p0['id'] in (119,120,121):
                    g['first_stage'].setdefault(str(p0['id']),g['my_turns']);g['max_dragon_energy']=max(g['max_dragon_energy'],len(p0.get('energyCards',[])))
            if g['my_turns']<3 or g['my_turns']==3 and current_side==seat:seen.update(p0['id'] for p0 in mine)
            if turn<=6:other_seen.update(p0['id'] for p0 in other['active']+other['bench'])
            oldwall=any(p0['id']==345 for p0 in other['active']);g['wall']|=oldwall
            if 0<now[1]<=2:
                g['exposure_eligible']=True
                g['late_exposed']=sorted(set(g['late_exposed'])|{p0['id'] for p0 in me['bench'] if p0['id'] in (1071,140)})
            prev=cur
        g['board3']=sorted(seen);g['opponent_early']=sorted(other_seen)
        g['prizes_left']=list(prior);g['same_turn_at_terminal']=current_side==seat and (seat,g['my_turns']) not in ended
        g['last_active']=current_side
        check(g['my_turns']==(g['turn']+int(g['starts']))//2,'own turn count')
        games.append(g);frames=[]
    check(len(games)==len(terms),'game length')
    return games
def safe_view(obs,seat):
    cur=obs['current']
    check(cur['yourIndex']==seat and not any(v for name in ['hand','prize'] for v in (cur['players'][1-seat].get(name) or [])),'visibility')
def audit_one(args):
    row,unpack=args;eid=row['id'];seat=row['seat']
    dest=TRACE/(str(eid)+'.json')
    if dest.is_file():
        old=load(dest);check(row==old['row'] and old['receipt']==ref(OL/'replays'/str(eid)/'download.json'),'resume');return ref(dest)
    x,receipt=raw_episode(row);terms=verify_source(x,row)
    games=public_games(x['steps'][0][0]['visualize'],seat,terms)
    opponent=identify(x,row)
    trace=hashlib.sha256();checked=0;bad=[];invalid=0;steps=x['steps'];opp_calls=0
    package=PackagedActor(unpack,seat,eid,OL/('entry-errors-'+str(os.getpid())+'.log'))
    try:
        for j,pair in enumerate(steps[:-1]):
            for side in (seat,1-seat):
                if pair[side]['status']!='ACTIVE':continue
                obs=pair[side]['observation'];real=act(steps[j+1],side)
                try:validate_action(obs,real)
                except ValueError:invalid+=1;continue
                if side!=seat:opp_calls+=1;continue
                if obs.get('select'):
                    safe_view(obs,seat)
                    c=obs['current'];r=c['round'];g=games[r-1];turn=c['turn'];my=c['players'][seat]
                    if turn>0:check(c['firstPlayer']==g['first'] and turn<=g['turn'],'terminal alignment')
                    if turn>0 and (turn-1+g['first'])%2==seat and obs['select']['context']==0:
                        pick=obs['select']['option'][real[0]];kind=pick['type'];card=None
                        if kind in (7,8,9):card=my['hand'][pick['index']]['id']
                        if kind==10 and pick.get('area') in (4,5):card=my['active' if pick['area']==4 else 'bench'][pick['index']]['id']
                        g['main_choices'].append(dict(step=j,turn=turn,own=(turn+1)//2,kind=kind,option=real,card=card,attack=pick.get('attackId'),prizes=[len(my['prize']),len(c['players'][1-seat]['prize'])],token=bool(obs.get('search_begin_input'))))
                actual=package.choose(obs);validate_action(obs,actual);checked+=1
                trace.update(json.dumps([j,real,actual],separators=(',',':')).encode())
                if actual!=real:bad.append(dict(step=j,actual=real,recomputed=actual))
    finally:package.close()
    return put(dest,dict(row=row,receipt=receipt,games=games,opponent=opponent,official_calls=checked,opponent_calls=opp_calls,invalid=invalid,
                         status=x['statuses'],episode_verified=x['info']['EpisodeId'],seat_names_match=x['info'].get('TeamNames')==[a.get('teamName') for a in row['agents']],
                         exact=not bad and not invalid,trace=trace.hexdigest(),mismatches=bad,package_cpu_seconds=dict(package.CPU_round_seconds)))
def run(s,h):
    check(h['status']=='replays_received','download incomplete')
    rows=load(verify(h['manifest']))['eligible']
    selected=[r for r in rows if load(OL/'replays'/str(r['id'])/'download.json')['success']]
    check(selected,'no successful replay')
    archive=verify(load(REL/'KAGGLE_SUBMISSION_RECEIPT.json')['archive']);check(digest(archive)==ANCHOR,'anchor')
    files,manifest=module(REL/'package.py').verified_member_map(archive)
    TRACE.mkdir(exist_ok=True)
    outputs=[]
    with tempfile.TemporaryDirectory(prefix='dm4-check-',dir=OL) as tmp:
        materialize_package(Path(tmp),files)
        with ProcessPoolExecutor(max_workers=4) as pool:
            for i in range(0,len(selected),8):
                if time.time()+90>=float(os.environ['DM3_CPU_DEADLINE']):break
                outputs.extend(pool.map(audit_one,[(row,Path(tmp)) for row in selected[i:i+8]]))
                print('checked',len(outputs),flush=True)
    if len(outputs)==len(selected):
        h['online_facts']=put(M/'DM4_REPLAY_FACTS.json',dict(at=utcnow(),manifest=h['manifest'],original=ref(archive),source='Official DM4 episodes only',traces=outputs,
                 downloads=[ref(OL/'replays'/str(r['id'])/'download.json') for r in rows],metadata=ref(METADATA),parser=ref(Path(__file__))))
        h['status']='online_parsed'
if __name__=='__main__':controlled('official-parity','engineering',1800,.6,run)
