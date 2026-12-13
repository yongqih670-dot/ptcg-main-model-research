"""Public board events only. Describe the preregistered losses without inferring concealed information."""
from dm5_stats import *
from collections import Counter
def parse(row,supporters):
    seat=row['task']['seat'];opp=1-seat
    with gzip.open(verify(row['replay']),'rt',encoding='utf8') as f:
        events=json.load(f)['steps'][0][0]['visualize']
    games=[]
    def blank():return dict(turns=0,evolutions=[],manual_and_effect_attachments=[],supporters=[],attacks=[],prize_track=[],walls=[],first_seen={},late_targets=set(),dive_allocations=[],early_board=[],largest_dragon_energy=0)
    g=blank();active=None;attack=None;prizes=(6,6);old_wall=None
    for stage in events:
        cur=stage['current'];turn=cur['turn'];me=cur['players'][seat];enemy=cur['players'][opp]
        if not turn:continue
        mine=me['active']+me['bench']
        for event in stage['logs']:
            typ=event['type'];who=event.get('playerIndex');card=event.get('cardId')
            if typ=='TurnStart':
                active=who;attack=None
                if active==seat:g['turns']+=1
            if who==seat:
                if typ=='Play' and card in supporters:g['supporters'].append([g['turns'],card])
                if typ=='Evolve':g['evolutions'].append([g['turns'],event['cardIdTarget'],card])
                if typ=='Attach':g['manual_and_effect_attachments'].append([g['turns'],card,event.get('cardIdTarget')])
                if typ=='Attack':
                    attack=event.get('attackId')
                    g['attacks'].append([g['turns'],card,attack,old_wall])
                    if card==121 and attack==154:g['dive_allocations'].append({})
            if (who==opp and typ=='HpChange' and event.get('putDamageCounter') and event.get('value',0)<0
                and active==seat and attack==154 and g['dive_allocations']):
                targets=g['dive_allocations'][-1];target=str(card)+'@'+str(event.get('serial'))
                targets[target]=targets.get(target,0)+abs(event['value'])//10
            if typ=='TurnEnd':attack=None
        wall=any(card['id']==345 for card in enemy['active'])
        if wall and not old_wall:g['walls'].append(turn)
        old_wall=wall
        if active==seat and 0<g['turns']<=3:
            g['early_board']=sorted(set(g['early_board'])|{x['id'] for x in mine})
        for x in mine:
            if x['id'] in (119,120,121):
                g['first_seen'].setdefault(str(x['id']),g['turns'])
                g['largest_dragon_energy']=max(g['largest_dragon_energy'],len(x.get('energyCards',[])))
        now=(len(me['prize']),len(enemy['prize']))
        if now!=prizes:
            g['prize_track'].append([turn,*now]);prizes=now
        if now[1]<=2:
            for x in me['bench']:
                if x['id'] in (1071,140):g['late_targets'].add(x['id'])
        if cur['result']>=0:
            g['late_targets']=sorted(g['late_targets']);g['remaining']=list(now)
            g['lost']=cur['result']==opp;g['round']=len(games)+1
            games.append(g);g=blank();active=None;attack=None;prizes=(6,6);old_wall=None
    check(len(games)==len(load(verify(row['series']))['games']),'game count')
    return dict(task=row['task'],replay=row['replay'],games=games)
def summary(docs):
    games=[g for r in docs for g in r['games'] if g['lost']]
    if not games:return dict(lost_games=0)
    def freq(fn):return sum(bool(fn(x)) for x in games)/len(games)
    def mean(v):return sum(v)/len(v) if v else None
    def attacks(k):return [[t for t,c,a,w in g['attacks'] if k(c,a)] for g in games]
    first=[entry[0] for entry in attacks(lambda c,a:c==121 and a==154) if entry]
    supporters=Counter(str(i) for g in games for t,i in g['supporters'])
    spread=[a for g in games for a in g['dive_allocations'] if a]
    targets=Counter()
    for a in spread:
        for key,num in a.items():targets[key.split('@')[0]]+=num
    return dict(complete_losses=len(docs),lost_games=len(games),early_dreepy=freq(lambda g:119 in g['early_board']),
        early_drakloak=freq(lambda g:120 in g['early_board']),early_dragapult=freq(lambda g:121 in g['early_board']),
        dragapult_reached=freq(lambda g:'121' in g['first_seen']),at_least_two_energy_cards_on_dragon=freq(lambda g:g['largest_dragon_energy']>=2),
        any_phantom_dive=len(first)/len(games),first_phantom_dive_own_turn_given_attack=mean(first),attacked_by_turn3=sum(i<=3 for i in first)/len(games),
        no_attack=freq(lambda g:not g['attacks']),no_supporter_in_first_3=freq(lambda g:not any(t<=3 for t,c in g['supporters'])),
        supporters=dict(supporters.most_common()),dive_counter_targets=dict(targets.most_common()),dive_with_targets=len(spread),
        multiple_targets=sum(len(a)>1 for a in spread)/len(spread) if spread else None,enemy_wall_active=freq(lambda g:g['walls']),
        attacks_into_wall=dict(Counter(str(c) for g in games for t,c,a,w in g['attacks'] if w)),
        late_bench_1071_or_140=freq(lambda g:g['late_targets']),late_bench_by_id=dict(Counter(str(c) for g in games for c in g['late_targets'])),
        mean_prizes_taken=mean([6-g['remaining'][0] for g in games]),mean_prizes_conceded=mean([6-g['remaining'][1] for g in games]))
def diagnose(h,stats,panels):
    meta=load(ROOT/'ptcg_lab/public_cg/metadata.json')
    supporters={c['cardId'] for c in meta['cards'] if c['cardType']==3}
    names={str(c['cardId']):c['name'] for c in meta['cards']}
    out={}
    for label in 'ABCDE':
        panel=panels[label];arms=panel['by_arm']
        rows=load(verify(h['indices'][label]))
        for opp in next(iter(arms.values())):
            values=[arm[opp]['both']['score'] for arm in arms.values()]
            if min(values)>=.55-1e-12 and max(values)-min(values)<.05-1e-12:continue
            key=label+'/'+opp;out[key]={}
            for arm in arms:
                picked=[]
                losses=sorted([r for r in rows if r['task']['opponent_prefix']==opp and r['task']['arm']==arm and r['outcome']=='loss'],key=lambda r:r['task']['id'])
                for seat in (0,1):picked.extend([r for r in losses if r['task']['seat']==seat][:6])
                if len(picked)<12:picked.extend([r for r in losses if r not in picked][:12-len(picked)])
                records=[parse(item,supporters) for item in picked]
                out[key][arm]=dict(losses=summary(records),full_loss_sample=records)
    needed={k for v in out.values() for entry in v.values() for kind in ('supporters','dive_counter_targets','attacks_into_wall') for k in entry['losses'].get(kind,{})}
    return locked('MATCHUP_DIAGNOSTICS.json',dict(groups=stats['groups'],matchups=out,names={k:names.get(k,k) for k in sorted(needed)},
              method='First 12 BO3 losses by ID per arm in a low or regressing matchup. Six per seat where available. Descriptive summaries condition on lost games in those series. Board and public actions only. Late exposure means present, not necessarily newly benched or knocked out. Attack against 345 uses preceding visible active. No causal attribution.',metadata=ref(ROOT/'ptcg_lab/public_cg/metadata.json')))
