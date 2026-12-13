"""Only public read endpoints. Standalone Kaggle SDK from host, no credential output."""
import contextlib,io,sys,time,os,json,hashlib,shutil,gzip
from pathlib import Path
from datetime import datetime,timezone,timedelta
stage=Path(__file__).resolve().parent
dest=stage/'online'
slug='the-pokemon-company-ptcg-ai-battle-challenge-playground'
def now():return datetime.now(timezone.utc)
def stamp():
    t=now()
    return {'UTC':t.isoformat(),'Beijing':t.astimezone(timezone(timedelta(hours=8))).isoformat()}
def save(f,value):
    with f.open('x',encoding='utf8') as o:json.dump(value,o,ensure_ascii=False,indent=2)
def cls(exc):
    code=getattr(getattr(exc,'response',None),'status_code',None) or getattr(exc,'status',None)
    return type(exc).__name__+(str(code) if isinstance(code,int) else '')
def fetch(label,call,folder):
    for j in range(3):
        try:
            if time.time()+75>float(os.environ['DM3_CPU_DEADLINE']):raise TimeoutError
            time.sleep(1.2)
            return call()
        except Exception as ex:
            save(folder/(label+'-retry-'+str(time.time_ns())+'.json'),dict(error=cls(ex),when=stamp(),attempt=j+1))
            if j==2 or '403' in cls(ex) or '401' in cls(ex) or isinstance(ex,TimeoutError):raise
            time.sleep(25 if '429' in cls(ex) else 3+6*j)
def snapshot(api):
    batch=dest/'snapshots'/str(time.time_ns());batch.mkdir(parents=True)
    first=stamp()
    def get(label,fn):
        out=fetch(label,fn,batch)
        save(batch/(label+'.json'),dict(checked=stamp(),rows=out))
        return out
    rows=get('slots',lambda:[{k:x.to_dict().get(k) for k in ('ref','date','description','publicScore','status','teamName','totalBytes')} for x in api.competition_submissions(slug,page_size=100) if x])
    assert any(int(x['ref'])==59733136 for x in rows)
    get('competition',lambda:[{k:x.get(k) for k in ('ref','teamCount','userRank','title','deadline')} for x in api.competitions_list(search='PTCG',page_size=20).to_dict()['competitions'] if x['ref'].rstrip('/').endswith('/'+slug)])
    try:
        fetch('board',lambda:api.competition_leaderboard_download(slug,path=str(batch),quiet=True),batch)
        save(batch/'board_time.json',stamp())
    except Exception:
        from kaggle.api.kaggle_api_extended import ApiGetLeaderboardRequest
        def lb():
            out=[];token=None
            with api.build_kaggle_client() as k:
                for _ in range(36):
                    r=ApiGetLeaderboardRequest();r.competition_name=slug;r.page_size=100;r.page_token=token
                    page=k.competitions.competition_api_client.get_leaderboard(r)
                    out.extend(x.to_dict() for x in page.submissions if x);token=page.next_page_token
                    if not token:break
                    time.sleep(1.2)
            return dict(complete=not token,rows=out)
        get('board',lb)
    for sid in (59696926,59733136):
        get(str(sid),lambda:[x.to_dict() for x in api.competition_list_episodes(sid) if x])
    save(batch/'ready.json',dict(start=first,end=stamp(),slug=slug))
def download(api):
    import gc
    src=json.loads((stage/'DM4_EPISODE_MANIFEST.json').read_bytes())
    assert src['submission_id']==59733136
    out=dest/'replays';out.mkdir(exist_ok=True)
    for row in src['eligible']:
        eid=int(row['id']);assert row['agents'][row['seat']]['submissionId']==59733136 and row['type']=='EPISODE_TYPE_PUBLIC' and row['state']=='COMPLETED'
        tag=out/str(eid)
        if (tag/'download.json').exists():continue
        if time.time()+90>float(os.environ['DM3_CPU_DEADLINE']) or shutil.disk_usage(stage).free<22*2**30:break
        tag.mkdir(exist_ok=True)
        def pull():
            folder=tag/str(time.time_ns());folder.mkdir()
            api.competition_episode_replay(eid,path=str(folder),quiet=True)
            f=folder/f'episode-{eid}-replay.json'
            with f.open('rb') as stream:
                data=stream.read()
            body=json.loads(data);assert 'steps' in body
            return f,data
        try:
            f,data=fetch('public-replay',pull,tag)
            # Preserve the original bytes and hash under lossless storage.
            packed=f.with_suffix('.json.gz')
            raw=hashlib.sha256(data).hexdigest()
            with packed.open('xb') as stream:stream.write(gzip.compress(data,compresslevel=2,mtime=0))
            assert hashlib.sha256(gzip.decompress(packed.read_bytes())).hexdigest()==raw
            item=dict(success=True,raw_bytes=len(data),raw_sha256=raw,compressed=packed.relative_to(stage).as_posix(),sha256=hashlib.sha256(packed.read_bytes()).hexdigest())
            # Only an SDK spool created by this invocation, never a preexisting asset.
            assert f.parent.parent==tag and f.resolve()==f and f.name==f'episode-{eid}-replay.json'
            f.unlink()
        except Exception as ex:
            item=dict(success=False,error=cls(ex))
        save(tag/'download.json',dict(**item,episode_id=eid,at=stamp(),source='KaggleApi.competition_episode_replay',submission_id=59733136))
        if not item['success'] and '403' in item['error']:time.sleep(10)
        gc.collect()
def main():
    from kaggle.api.kaggle_api_extended import KaggleApi
    api=KaggleApi();api.authenticate()
    {'snapshot':snapshot,'replays':download}[sys.argv[1]](api)
try:
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):main()
except BaseException as ex:
    print('Official read error',cls(ex))
    sys.exit(1)
