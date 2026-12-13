"""Freeze official returned rows before any replay analysis."""
from dm6_base import *
from collections import Counter
import csv,zipfile,io
from datetime import datetime,timezone,timedelta
def record(rows):
    w=sum(t['reward']>0 for t in rows);l=sum(t['reward']<0 for t in rows);n=len(rows);d=n-w-l
    return dict(BO3=n,w=w,l=l,d=d,strict=w/n if n else None,score=(w+.5*d)/n if n else None)
def seats(rows):
    return {**record(rows),'seats':[record([r for r in rows if r['seat']==i]) for i in [0,1]]}
def classify(x,sid,own,cut):
    if x.get('type')!='EPISODE_TYPE_PUBLIC':return x.get('type','unknown')
    if x.get('state')!='COMPLETED':return 'not_completed'
    a=x.get('agents',[])
    if len(a)!=2 or sorted(k.get('index',0) for k in a)!=[0,1]:return 'ambiguous_seat'
    if any(not k.get('submissionId') for k in a):return 'unknown_id'
    if len(set(k.get('teamId') for k in a))<2 or len(set(k['submissionId'] for k in a))<2:return 'self'
    me=[k for k in a if k['submissionId']==sid and k['teamId']==own]
    if len(me)!=1:return 'ambiguous_self'
    if not x.get('createTime') or not x.get('endTime') or not datetime.fromisoformat(x['createTime'])<=datetime.fromisoformat(x['endTime'])<=cut:return 'time_anomaly'
    if sum(k.get('reward',0) for k in a) or abs(me[0].get('reward',0))>1:return 'bad_reward'
    return 'eligible'
def freeze():
    s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
    check(h['status']=='snapshot_received','snapshot state')
    obj=h['raw_snapshot']
    def get(f):return load(verify(obj[f+'.json']))
    sl=sorted(get('slots')['rows'],key=lambda x:x['date'],reverse=True)[:2];comp=get('competition')['rows'][0]
    check([int(i['ref']) for i in sl]==[59733136,59696926] and sl[0]['description']==load(REL/'KAGGLE_SUBMISSION_RECEIPT.json')['marker'] and sl[0]['totalBytes']==(REL/'submission.tar.gz').stat().st_size,'incumbent')
    with zipfile.ZipFile(verify(next(v for k,v in obj.items() if k.endswith('.zip')))) as z:
        raw=list(csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode('utf-8-sig'))))
    board={int(x['TeamId']):dict(rank=int(x['Rank']),score=float(x['Score'])) for x in raw}
    own=next(int(x['TeamId']) for x in raw if x['TeamName']==sl[0]['teamName'] and int(x['Rank'])==int(comp['userRank']))
    check(len(board)==len(raw),'nonunique board')
    summaries={};manifests={}
    for submission in sl:
        sid=int(submission['ref']);sample=get(str(sid));rows=sample['rows'];cut=datetime.fromisoformat(sample['checked']['UTC'])
        by={};extra=[];eligible=[]
        for x in rows:
            if x['id'] in by:
                check(x==by[x['id']],'episode conflict')
                extra.append(dict(reason='duplicate',id=x['id']));continue
            by[x['id']]=x
            reason=classify(x,sid,own,cut)
            if reason!='eligible':
                extra.append(dict(reason=reason,record=x));continue
            x['agents'].sort(key=lambda a:a.get('index',0))
            idx=next(a.get('index',0) for a in x['agents'] if a['submissionId']==sid)
            foe=x['agents'][1-idx];op=board.get(foe.get('teamId'))
            eligible.append(dict(**x,seat=idx,reward=x['agents'][idx].get('reward',0),opponent=foe['submissionId'],opponent_team=foe.get('teamId'),current_team_proxy=op))
        eligible.sort(key=lambda t:(datetime.fromisoformat(t['endTime']),t['id']))
        summaries[sid]=dict(slot=submission,episodes_returned=len(rows),excluded=dict(Counter(i['reason'] for i in extra)),
                all=seats(eligible),last20=seats(eligible[-20:]),prior20=seats(eligible[:-20]),last50=seats(eligible[-50:]),prior50=seats(eligible[:-50]),partition=dict(early=seats(eligible[:-50]),prior30=seats(eligible[-50:-20]),latest20=seats(eligible[-20:])))
        manifests[sid]=dict(submission_id=sid,source=obj[str(sid)+'.json'],eligible=eligible,excluded=extra,at=sample['checked'],order='endTime ascending then ID',dedup='episode id exact',restriction='diagnostic only',pagination='Official list_submission_episodes accepts a submission ID only, no page token. Scope is returned records only. No current team scores attributed to time of play.')
    boardinfo=dict(downloaded=get('board_time'),teams=len(board),our_team_id=own,our=board[own],rank100=next(row['score'] for row in board.values() if row['rank']==100),at_least_1100=sum(row['score']>=1100 for row in board.values()),rank_if_1100=1+sum(row['score']>1100 for row in board.values()))
    h['manifest']=put(M/'DM4_EPISODE_MANIFEST.json',manifests[DSID])
    h['DM3_manifest']=put(M/'DM3_EPISODE_MANIFEST.json',manifests[59696926])
    h['snapshot']=put(M/'ONLINE_SNAPSHOT.json',dict(queries=get('ready'),competition=comp,board=boardinfo,slots=summaries,inputs=obj,DM4=h['manifest'],DM3=h['DM3_manifest'],source='Kaggle SDK public leaderboard, submissions and episode lists. Independent collection instants in inputs.',raw_kaggle_writes=0))
    h['status']='manifest_ready'
    publish(s,'Frozen public episode list. Read only eligible public DM4 replays for offline diagnosis.')
    print(boardinfo,summaries[DSID]['all'],summaries[DSID]['last50'])
if __name__=='__main__':
    with exclusive(LOCK):freeze()
