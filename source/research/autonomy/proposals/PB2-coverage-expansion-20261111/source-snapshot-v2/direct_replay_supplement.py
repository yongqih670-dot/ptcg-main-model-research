"""Bounded public replay preparation; never writes the active research controller."""
from pathlib import Path
import argparse, csv, datetime, gzip, hashlib, io, json, os, socket, sys, time
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[5]
TASK = Path(__file__).resolve().parents[1]
OLD = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109'
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.'+path.name+'.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def event(path, value):
    with Path(path).open('a',encoding='utf-8') as f:
        f.write(json.dumps({'at':now(),**value},ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())

def direct_session(log):
    # Process-local only. No Windows proxy/VPN/user configuration is changed.
    removed=[]
    for k in list(os.environ):
        if k.lower() in ('http_proxy','https_proxy','all_proxy'):
            removed.append(k);os.environ.pop(k,None)
    os.environ['NO_PROXY']='*';os.environ['no_proxy']='*'
    import urllib.request
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    import requests
    session=requests.Session();session.trust_env=False;session.proxies.clear()
    original=session.send
    def send(request, **kw):
        parsed=urlparse(request.url)
        if parsed.scheme!='https':raise ValueError('Only HTTPS public data transport')
        allowed=('kaggle.com','googleapis.com','googleusercontent.com','kaggleusercontent.com')
        if not any(parsed.hostname==h or parsed.hostname.endswith('.'+h) for h in allowed):
            raise ValueError('Unexpected public data redirect host')
        kw['proxies']={};kw['verify']=True;kw.setdefault('timeout',(10,30))
        response=original(request,**kw)
        peer=None
        try:peer=list(response.raw._connection.sock.getpeername())
        except (AttributeError,OSError):pass
        event(log,{'host':parsed.hostname,'status':response.status_code,'explicit_proxy_used':False,
            'trust_env':False,'peer':peer,'signed_query_and_credentials_not_logged':True})
        return response
    session.send=send
    return session,removed

def bounded_get(session,url,limit,**kw):
    with session.get(url,stream=True,timeout=(10,30),**kw) as response:
        response.raise_for_status();data=bytearray()
        for block in response.iter_content(65536):
            data.extend(block)
            if len(data)>limit:raise ValueError('Metadata byte limit')
        return bytes(data)

def idle():
    state=read(ROOT/'research/autonomy/state.json')
    stop=ROOT/'research/autonomy/STOP'
    if stop.exists() and read(stop).get('phase')!='NT1':
        raise RuntimeError('A newer user stop is present')
    if state.get('forward_phases',{}).get('PB1',{}).get('user_stop'):
        raise RuntimeError('The main phase has a user stop')
    own_run=os.environ.get('PTCG_PB2_DATA_RUN_ID')
    lock=ROOT/'research/autonomy/job.lock'
    if own_run:
        job=state.get('active_job') or {}
        if (state.get('active_run_id')!=own_run or job.get('run_id')!=own_run
                or job.get('job_kind')!='PB2_supplemental_data_preparation'
                or not lock.exists() or read(lock).get('run_id')!=own_run):
            raise RuntimeError('Registered supplemental data worker no longer owns its job')
    elif state.get('active_job') or state.get('active_run_id') or lock.exists():
        raise RuntimeError('Main controlled job active: defer supplemental bulk data work')
    import psutil
    latest=read(ROOT/'research/autonomy/latest-continuation.json')
    executor=latest.get('current_finite_executor') or {}
    identity=executor.get('execution') or {}
    if identity.get('path'):
        execution=read(ROOT/identity['path']);pid=execution.get('PID')
        if pid and psutil.pid_exists(pid):
            proc=psutil.Process(pid)
            if not execution.get('process_created') or abs(proc.create_time()-execution['process_created'])<1:
                raise RuntimeError('Finite main executor still active between jobs: defer bulk preparation')
    return state

def catalog(args):
    folder=TASK/'catalog';folder.mkdir(exist_ok=True)
    out=folder/'CATALOG.json'
    if out.exists():raise ValueError('Catalog already frozen')
    session,removed=direct_session(folder/'direct-http.jsonl');began=time.monotonic()
    try:
        raw=bounded_get(session,'https://www.kaggle.com/api/v1/datasets/list',8*2**20,
            params={'search':'PTCG AI Battle Challenge Playground Episodes','user':'kaggle','sortBy':'updated','page':1,'pageSize':50})
        (folder/'official-list-response.json').write_bytes(raw)
        body=json.loads(raw);rows=body if isinstance(body,list) else body.get('datasets',[])
        prefix='kaggle/the-pokemon-company-ptcg-ai-battle-challenge-playground-episodes-'
        sources=[]
        for row in rows:
            ref=row.get('ref','')
            if ref.startswith(prefix):
                try:day=datetime.date.fromisoformat(ref[-10:])
                except ValueError:continue
                if day<datetime.datetime.now(datetime.timezone.utc).date():
                    sources.append({'source':ref,'date':str(day),'dataset_version':int(row.get('currentVersionNumber',1))})
        sources=sorted(sources,key=lambda r:r['date'],reverse=True)[:2]
        if len(sources)!=2:raise ValueError('Need two actually published recent official dates')
        manifests=[]
        for source in sources:
            url='https://www.kaggle.com/api/v1/datasets/download/'+source['source']+'/manifest.csv'
            raw=bounded_get(session,url,16*2**20,params={'datasetVersionNumber':source['dataset_version'],'raw':'true'})
            path=folder/(source['date']+'-manifest.csv');path.write_bytes(raw)
            records=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
            if not records or not {'episode_id','size_bytes'}<=set(records[0]):raise ValueError('Official manifest schema differs')
            manifests.append({**source,'path':path.relative_to(ROOT).as_posix(),'sha256':digest(path),'records':len(records)})
            time.sleep(3)
        save(out,{'at':now(),'complete':True,'manifests':manifests,'direct_only':True,'removed_proxy_variable_names':removed,
            'CPU_seconds':time.monotonic()-began,'no_training_or_controller_state_changed':True})
        print(json.dumps(read(out),ensure_ascii=False))
    finally:
        session.close();save(folder/'CPU_ACCOUNTING_PENDING.json',{'at':now(),'CPU_seconds':time.monotonic()-began,
            'GPU_seconds':0,'accounting_status':'pending_main_controller_reconciliation','new_scientific_raw':0})

def select(args):
    cat=read(TASK/'catalog/CATALOG.json')
    excluded={str(x['episode_id']) for x in read(OLD/'CORPUS_4000_FROZEN_MANIFEST.json')['episodes']}
    test=read(OLD/'OFFLINE_TEST_500_IDS_FROZEN.json')['episodes'];excluded|={str(x['episode_id']) for x in test}
    rows=[]
    for manifest in cat['manifests']:
        path=ROOT/manifest['path']
        if digest(path)!=manifest['sha256']:raise ValueError('Pinned manifest changed')
        with path.open(encoding='utf-8-sig',newline='') as f:
            candidates=[dict(x,source=manifest['source'],date=manifest['date'],dataset_version=manifest['dataset_version'])
                for x in csv.DictReader(f) if str(x['episode_id']) not in excluded]
        candidates.sort(key=lambda x:hashlib.sha256(('PB2-coverage-20261111/'+str(x['episode_id'])).encode()).hexdigest())
        rows+=candidates[:args.count//2]
    if len(rows)!=args.count or len({x['episode_id'] for x in rows})!=args.count:raise ValueError('Insufficient unique unseen sources')
    original=sum(int(x['size_bytes']) for x in rows);reserved=sum(int(x['size_bytes']) for x in test)
    state=read(ROOT/'research/autonomy/state.json');available=(64-state['budget_used']['raw_replay_download_gib'])*2**30
    if original>5*2**30 or 6*2**30+reserved+256*2**20>available:raise ValueError('Supplement/test reserve would exceed confirmed64GiB')
    path=TASK/'SUPPLEMENT_MANIFEST.json'
    if path.exists():raise ValueError('Never replace frozen selection')
    save(path,{'at':now(),'schema':'PB2_development_supplement_v1','episodes':rows,'selection':'two newest actually published dates; equal stratification; fixed hash; no deck/result filtering before source inspection',
        'count':len(rows),'original_bytes':original,'maximum_cumulative_attempt_raw_bytes':6*2**30,'reserved_test_raw_bytes':reserved,
        'prior_corpus_and_reserved_test_excluded':True,'source_manifests':cat['manifests'],'direct_only':True,
        'not_yet_admitted_to_training':True,'global_raw_GiB_at_selection':state['budget_used']['raw_replay_download_gib']})
    print({'selected':len(rows),'source_GiB':original/2**30,'dates':[x['date'] for x in cat['manifests']]})

def download(args):
    idle();plan=read(TASK/'SUPPLEMENT_MANIFEST.json');folder=TASK/f'download-batch-{args.batch:03d}'
    folder.mkdir(exist_ok=False);started=time.monotonic();deadline=started+args.seconds
    target=TASK/'replays';target.mkdir(exist_ok=True)
    session,removed=direct_session(folder/'direct-http.jsonl')
    ledger={'at':now(),'plan_sha256':digest(TASK/'SUPPLEMENT_MANIFEST.json'),'direct_only':True,
        'removed_proxy_variable_names':removed,'attempts':[],'complete_files':[],'raw_bytes_charged':0,'complete':False}
    previous=[]
    for p in TASK.glob('download-batch-*/DOWNLOAD_ACCOUNTING.json'):previous.append(read(p))
    charged=sum(x['raw_bytes_charged'] for x in previous)
    applied=sum(read(p)['raw_bytes_charged'] for p in TASK.glob('download-batch-*/ACCOUNTING_APPLIED.json'))
    pending_prior=max(0,charged-applied)
    done={x['episode_id'] for old in previous for x in old['complete_files']}
    counts={}
    for old in previous:
        for row in old['attempts']:counts[row['episode_id']]=counts.get(row['episode_id'],0)+1
    def publish():
        ledger.update(at=now(),CPU_seconds=time.monotonic()-started)
        save(folder/'DOWNLOAD_ACCOUNTING.json',ledger)
    try:
        for row in plan['episodes']:
            eid=str(row['episode_id'])
            if eid in done:continue
            idle()
            if time.monotonic()>deadline-75:break
            if counts.get(eid,0)>=2:continue
            expected=int(row['size_bytes'])
            if charged+ledger['raw_bytes_charged']+expected>plan['maximum_cumulative_attempt_raw_bytes']:break
            state=read(ROOT/'research/autonomy/state.json')
            if (state['budget_used']['raw_replay_download_gib']*2**30+pending_prior+ledger['raw_bytes_charged']+expected
                    +plan['reserved_test_raw_bytes']+256*2**20>64*2**30):raise ValueError('Global replay quota including unopened test reserve')
            import shutil
            if shutil.disk_usage(ROOT).free<20*2**30+expected:raise ValueError('Original physical free reserve')
            projected=state['budget_used']['new_workspace_artifacts_gib']*2**30+expected
            if projected>240*2**30:raise ValueError('Original local workspace limit')
            final=target/(eid+'.json.gz')
            if final.exists():raise ValueError('Unreconciled original source exists')
            partial=target/(eid+f'.batch{args.batch:03d}.partial.gz')
            entry={'episode_id':eid,'attempt':counts.get(eid,0)+1,'raw_bytes_charged':expected,'received_raw_bytes':0,'status':'started'}
            ledger['raw_bytes_charged']+=expected;ledger['attempts'].append(entry);publish()
            response=None;h=hashlib.sha256();transfer_start=time.monotonic();received=0
            try:
                url='https://www.kaggle.com/api/v1/datasets/download/'+row['source']+'/'+eid+'.json'
                response=session.get(url,params={'datasetVersionNumber':row['dataset_version'],'raw':'true'},stream=True,timeout=(10,30))
                response.raise_for_status()
                with partial.open('xb') as raw:
                    with gzip.GzipFile(fileobj=raw,mode='wb',filename='',mtime=0,compresslevel=3) as packed:
                        for block in response.iter_content(256*1024):
                            if time.monotonic()>deadline-15:raise TimeoutError('Finite download closing reserve')
                            received+=len(block)
                            if received>expected:raise ValueError('Pinned source size exceeded')
                            h.update(block);packed.write(block)
                            delay=received/(4*2**20)-(time.monotonic()-transfer_start)
                            if delay>0:time.sleep(min(delay,1))
                    raw.flush();os.fsync(raw.fileno())
                if received!=expected:raise ValueError('Pinned source length differs')
                restored=hashlib.sha256();restored_size=0
                with gzip.open(partial,'rb') as f:
                    for block in iter(lambda:f.read(1024*1024),b''):restored.update(block);restored_size+=len(block)
                if restored.hexdigest()!=h.hexdigest() or restored_size!=expected:raise ValueError('Lossless restored source differs')
                os.replace(partial,final);entry.update(status='complete',received_raw_bytes=received)
                ledger['complete_files'].append({'episode_id':eid,'path':final.relative_to(ROOT).as_posix(),'raw_bytes':expected,
                    'raw_sha256':h.hexdigest(),'stored_bytes':final.stat().st_size,'stored_sha256':digest(final),
                    'source':row['source'],'date':row['date'],'dataset_version':row['dataset_version'],'lossless_roundtrip_verified':True})
                done.add(eid)
            except Exception as exc:
                entry.update(status='failed',received_raw_bytes=received,error_type=type(exc).__name__,
                    http_status=response.status_code if response is not None else None)
                publish()
                # Never switch to a proxy or multiply a failing service load.
                raise
            finally:
                if response is not None:response.close()
            publish()
            if len(done)%10==0:print(json.dumps({'complete':len(done),'target':plan['count'],'batch':args.batch}),flush=True)
            delay=3-(time.monotonic()-transfer_start)
            if delay>0:time.sleep(delay)
        ledger['complete']=len(done)==plan['count'];ledger['total_complete_sources']=len(done)
    finally:
        session.close();publish()
        save(folder/'CPU_ACCOUNTING_PENDING.json',{'at':now(),'CPU_seconds':time.monotonic()-started,'GPU_seconds':0,
            'raw_bytes_charged':ledger['raw_bytes_charged'],'accounting_status':'pending_main_controller_reconciliation',
            'no_active_controller_state_mutated':True,'new_scientific_raw':0})
        print(json.dumps({'batch':args.batch,'complete_files':len(ledger['complete_files']),'all_complete':ledger['complete'],
            'CPU_seconds':ledger['CPU_seconds'],'raw_GiB_charged':ledger['raw_bytes_charged']/2**30}),flush=True)

def audit(args):
    idle();started=time.monotonic();deadline=started+args.seconds
    import collections,gc,psutil
    process=psutil.Process();process.cpu_affinity(process.cpu_affinity()[:1])
    if os.name=='nt':process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
    from ptcg_lab.pb1_replays import extract_public_episode,trajectory_digest
    from ptcg_lab.token_features import forced_selection
    from pb1_audit import archetype
    plan=read(TASK/'SUPPLEMENT_MANIFEST.json');wanted={str(x['episode_id']) for x in plan['episodes']}
    source_rows={}
    for p in TASK.glob('download-batch-*/DOWNLOAD_ACCOUNTING.json'):
        for row in read(p)['complete_files']:
            if row['episode_id'] in source_rows:raise ValueError('Duplicate completed source receipt')
            source_rows[row['episode_id']]=row
    if set(source_rows)!=wanted:raise ValueError('Finish fixed original sources before corpus audit')
    reserved={str(x['episode_id']) for x in read(OLD/'OFFLINE_TEST_500_IDS_FROZEN.json')['episodes']}
    if wanted & reserved:raise ValueError('Reserved test source must not be opened')
    old=read(ROOT/'runs/20261109T192746Z_pb1-audit_04970a/audit-series.json')
    seen={x['visible_BO3_trajectory_sha256']:x['episode_id'] for x in old['series']}
    previous={x['episode_id']:x for x in read(TASK/'AUDIT_PROGRESS.json')['rows']} if (TASK/'AUDIT_PROGRESS.json').exists() else {}
    for row in previous.values():
        if row.get('visible_BO3_trajectory_sha256'):seen[row['visible_BO3_trajectory_sha256']]=row['episode_id']
    cards={x['cardId']:x for x in read(ROOT/'ptcg_lab/public_cg/metadata.json')['cards']}
    fee=TASK/f'audit-CPU-{args.batch:03d}.json'
    if fee.exists():raise ValueError('Never overwrite a prior audit cost')
    rows=list(previous.values())
    try:
        for eid,source in source_rows.items():
            if eid in previous:continue
            idle()
            if time.monotonic()>deadline-30:break
            result={'episode_id':eid,'source':source,'normal_complete_BO3':False,'scientific_training_admitted':False}
            try:
                path=ROOT/source['path']
                if digest(path)!=source['stored_sha256']:raise ValueError('Compressed original hash differs')
                with gzip.open(path,'rb') as f:raw=f.read()
                if len(raw)!=source['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=source['raw_sha256']:
                    raise ValueError('Full original source bytes differ')
                episode=json.loads(raw);del raw
                if str(episode.get('info',{}).get('EpisodeId'))!=eid:raise ValueError('Official source ID differs')
                records,summary=extract_public_episode(episode,'PB2/'+eid)
                visible_hash=trajectory_digest(records)
                teachers=episode.get('info',{}).get('Agents',[])
                decks=[]
                for seat,deck in summary['own_decks'].items():
                    ids=dict(collections.Counter(deck));pokemon=dict(collections.Counter(cards.get(c,{}).get('name','UNKNOWN:'+str(c))
                        for c in deck if cards.get(c,{}).get('cardType')==0))
                    decks.append({'seat':seat,'deck_sha256':hashlib.sha256(json.dumps(sorted(deck),separators=(',',':')).encode()).hexdigest(),
                        'ids':ids,'pokemon':pokemon,'archetype':archetype(pokemon),'teacher_display_name':teachers[seat].get('Name','UNKNOWN') if seat<len(teachers) else 'UNKNOWN',
                        'teacher_identity_is_unverified_display_name':True,
                        'actor_visible_decisions':sum(x['seat']==seat for x in records),
                        'nonforced_decisions':sum(x['seat']==seat and not forced_selection(x['observation']['select']) for x in records),
                        'unknown_public_metadata_card_ids':[c for c in ids if c not in cards],
                        'inherited_encoder_card_ids_beyond1267':[c for c in ids if c>1267],
                        'inherited_encoder_attack_ids_beyond1556':sorted({a for c in ids for a in cards.get(c,{}).get('attacks',[]) if a>1556})})
                duplicate=seen.get(visible_hash);seen[visible_hash]=eid
                result.update(normal_complete_BO3=True,visible_BO3_trajectory_sha256=visible_hash,duplicate_of_episode_id=duplicate,
                    decks=decks,rounds=summary['rounds'],actor_visible_decisions=len(records),module_version=summary['module_version'],
                    source_episode_create_time=episode.get('info',{}).get('CreateTime'),
                    all_source_actions_checked_against_source_legal_options=True,actor_hidden_card_visibility_checked=True,
                    descriptive_terminal_rewards=episode.get('rewards'),no_result_based_source_removal=True)
                del records,episode,summary
            except Exception as exc:
                result.update(error_type=type(exc).__name__,error=str(exc)[:240],original_retained=True)
            rows.append(result);save(TASK/'AUDIT_PROGRESS.json',{'at':now(),'rows':rows,'target_sources':len(wanted)})
            gc.collect()
            if len(rows)%20==0:print(json.dumps({'audited':len(rows),'target':len(wanted)}),flush=True)
        complete=len(rows)==len(wanted)
        if complete:
            save(TASK/'SUPPLEMENT_AUDIT.json',{'at':now(),'complete':True,'rows':rows,
                'source_files':len(rows),'normal_complete_BO3':sum(x['normal_complete_BO3'] for x in rows),
                'duplicate_visible_trajectories':sum(bool(x.get('duplicate_of_episode_id')) for x in rows),
                'invalid_sources_retained':sum(not x['normal_complete_BO3'] for x in rows),
                'no_test_sources_opened':True,'scientific_training_admitted':False,
                'scope':'Source/deck/actor-visible legal action audit only; no new encoded feature parity, native policy strength or GPU acceptance claimed',
                'source_hashes':{p:digest(ROOT/p) for p in ['ptcg_lab/pb1_replays.py','ptcg_lab/agents.py','ptcg_lab/replay_data.py','scripts/pb1_audit.py']}})
        print(json.dumps({'audit_complete':complete,'processed':len(rows),'target':len(wanted)}),flush=True)
    finally:
        save(fee,{'at':now(),'CPU_seconds':time.monotonic()-started,'GPU_seconds':0,
            'accounting_status':'pending_main_controller_reconciliation','new_scientific_raw':0,'processed':len(rows)})

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['catalog','select','download','audit'])
    parser.add_argument('--count',type=int,default=400);parser.add_argument('--batch',type=int,default=1)
    parser.add_argument('--seconds',type=int,default=1500);args=parser.parse_args()
    if not 30<=args.seconds<=1800:raise ValueError('Bounded1800s data operation only')
    try:
        {'catalog':catalog,'select':select,'download':download,'audit':audit}[args.command](args)
    except Exception as exc:
        response=getattr(exc,'response',None)
        detail=str(exc) if type(exc).__name__ in ('ValueError','RuntimeError','TimeoutError') else 'Operation failed; credentials and signed URLs omitted'
        print(json.dumps({'error_type':type(exc).__name__,'detail':detail[:300],
            'http_status':getattr(response,'status_code',None),'proxy_fallback_attempted':False}),flush=True)
        raise SystemExit(1)
