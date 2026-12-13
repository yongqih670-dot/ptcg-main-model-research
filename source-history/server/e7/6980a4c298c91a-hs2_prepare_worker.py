"""Resident expanded labels; return compact receipts, keep official originals."""
from pathlib import Path
from collections import Counter
import gzip,hashlib,json,os,sys,time,urllib.request,urllib.parse,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.hs1_replay_labels import extract_aligned,SCHEMA
from ptcg_lab.pb1_replays import extract_public_episode,trajectory_digest
from ptcg_lab.server_workspace import owned_root


def reference(path,root):return {'path':path.relative_to(root).as_posix(),'bytes':path.stat().st_size,'sha256':sha256(path)}


def write_gzip(path,values,root):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    with temporary.open('xb') as raw:
        with gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=1,mtime=0) as stream:
            for row in values:stream.write((json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n').encode())
        raw.flush();os.fsync(raw.fileno())
    temporary.replace(path);return reference(path,root)


def main():
    p=read_json(sys.argv[1]);root=owned_root(p['project_root'],p['project_id']);job=Path(p['job']);output=ROOT/p['output_folder'];output.mkdir(parents=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==str(root/'.venv')
    for key in ['roster','packages','download_tickets','reuse_index']:assert sha256(ROOT/p[key]['path'])==p[key]['sha256']
    roster=read_json(ROOT/p['roster']['path']);packages=read_json(ROOT/p['packages']['path'])['packages'];tickets=read_json(ROOT/p['download_tickets']['path'])['packages']
    resident=root/'datasets/HS2-scale-20261116';resident.mkdir(mode=0o700,parents=True,exist_ok=True);raw_folder=resident/'official-originals';raw_folder.mkdir(mode=0o700,exist_ok=True)
    ledger=read_json(resident/'download-ledger.json') if (resident/'download-ledger.json').exists() else {'attempts':[],'complete':{}}
    baseline_raw=sum(v['original_bytes_charged'] for v in ledger['attempts']);rows=[];phase='official_package_acquisition';archives={};seen=set(roster['protected_public_trajectory_sha256']);old_train_hashes={v['public_trajectory_sha256'] for v in roster['sources'] if v.get('previous_training')};last_checkpoint=time.monotonic()
    current_bytes=0
    def report():
        counts=Counter(v['partition'] for v in rows if v['status']=='aligned');reserved=sum(v['status']=='reserved_test_public_hash_only' for v in rows)
        result={'at':utcnow(),'case':'HS2_prepare','complete':len(rows)==len(roster['sources']),'active_stage':phase,'processed_BO3':len(rows),'requested_BO3':len(roster['sources']),
          'aligned_training_BO3':counts['train'],'aligned_validation_BO3':counts['validation'],'reserved_test_BO3':reserved,'rejected_or_duplicate_BO3':sum(v['status'] in ('rejected','duplicate_or_protected') for v in rows),
          'official_packages_complete':len(ledger['complete']),'official_packages_target':len(packages),'current_download_bytes':current_bytes,
          'raw_download_original_bytes_charged':sum(v['original_bytes_charged'] for v in ledger['attempts'])-baseline_raw,
          'new_model_or_optimizer_steps':0,'actual_successfully_optimized_training_BO3':0,'PPO_decision_credit':0,'test_private_labels_opened':False,
          'resident_dataset':str(resident),'same_accepted_label_schema':SCHEMA,'all_originals_and_rejections_preserved':True}
        atomic_json(job/'progress.json',result);return result
    report()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for package in packages:
        day=package['date'];path=raw_folder/(day+'.zip')
        if day in ledger['complete']:
            assert path.stat().st_size==package['bytes'] and ledger['complete'][day]['sha256']==package['sha256'];continue
        assert time.time()<p['work_deadline_unix']-120
        charge=package['expected_original_bytes'];assert sum(v['original_bytes_charged'] for v in ledger['attempts'])-baseline_raw+charge<=p['raw_download_bytes_remaining']
        attempt={'date':day,'at':utcnow(),'original_bytes_charged':charge,'status':'started'};ledger['attempts'].append(attempt);atomic_json(resident/'download-ledger.json',ledger);report()
        url=tickets[day]['url'];parsed=urllib.parse.urlparse(url);assert parsed.scheme=='https' and parsed.hostname=='storage.googleapis.com'
        temporary=raw_folder/(day+'.attempt%02d.partial'%sum(v['date']==day for v in ledger['attempts']));digest=hashlib.sha256();current_bytes=0;last=time.monotonic()
        try:
            with opener.open(url,timeout=30) as response,temporary.open('xb') as stream:
                assert response.status==200
                while True:
                    block=response.read(2**20)
                    if not block:break
                    assert time.time()<p['work_deadline_unix']-90;current_bytes+=len(block);assert current_bytes<=package['bytes'];stream.write(block);digest.update(block)
                    if time.monotonic()-last>=10:report();last=time.monotonic()
                stream.flush();os.fsync(stream.fileno())
            assert current_bytes==package['bytes'] and digest.hexdigest()==package['sha256']
            temporary.replace(path);ledger['complete'][day]={'sha256':digest.hexdigest(),'bytes':current_bytes};attempt.update(status='complete',payload_bytes=current_bytes);atomic_json(resident/'download-ledger.json',ledger);report()
        except Exception as exc:
            attempt.update(status='failed',payload_bytes=current_bytes,error_type=type(exc).__name__);atomic_json(resident/'download-ledger.json',ledger);report()
            # Signed URLs are deliberately absent from exception text and logs.
            raise RuntimeError('Official archive transfer failed; original attempt retained: '+type(exc).__name__) from None
    phase='incremental_chronological_alignment';current_bytes=0
    prior_root=root/'jobs'/p['reuse_source_run']/'control';prior_path=prior_root/p['reuse_index']['path'];assert sha256(prior_path)==p['reuse_index']['sha256'];reuse={v['episode_id']:v for v in read_json(prior_path)['sources']}
    journal=resident/'aligned-source-journal.jsonl'
    if journal.exists():
        data=journal.read_bytes();assert not data or data.endswith(b'\n');rows=[json.loads(line) for line in data.splitlines()]
        seen.update(v['public_trajectory_sha256'] for v in rows if v['status'] in ('aligned','reserved_test_public_hash_only'))
    done={v['episode_id'] for v in rows};assert len(done)==len(rows)
    sources=sorted(roster['sources'],key=lambda v:({'test':0,'validation':1,'train':2}[v['partition']],v['episode_id']))
    def checkpoint():
        nonlocal last_checkpoint
        value={'at':utcnow(),'sources':rows,'roster':p['roster'],'resident_root':str(root),'schema':SCHEMA,'test_private_labels_opened':False}
        target=resident/'index-current.json';previous=resident/'index-previous.json'
        if target.exists():atomic_json(previous,read_json(target))
        atomic_json(target,value);atomic_json(output/'index.json',value);report();last_checkpoint=time.monotonic()
    for source in sources:
        eid=source['episode_id']
        if eid in done:continue
        if time.time()>p['work_deadline_unix']-90:break
        row={'episode_id':eid,'partition':source['partition'],'status':'pending','source_raw_sha256':source['raw_sha256']}
        try:
            if source.get('previous_training'):
                original=reuse[eid];assert original['status']=='aligned';digest=source['public_trajectory_sha256'];examples=None
            else:
                day=source['date']
                if day not in archives:archives[day]=zipfile.ZipFile(raw_folder/(day+'.zip'))
                raw=archives[day].read(source['archive_member']);assert hashlib.sha256(raw).hexdigest()==source['raw_sha256'];episode=json.loads(raw);del raw
                if source['partition']=='test':
                    public_records,_=extract_public_episode(episode,'HS2/'+eid);digest=trajectory_digest(public_records);del public_records;examples=None
                else:
                    examples,summary=extract_aligned(episode,eid)
                    def records():
                        for actor,_ in examples:
                            action=episode['steps'][actor['step']+1][actor['seat']]['action'];action=action['action'] if isinstance(action,dict) else action
                            yield {**actor,'action':action}
                    digest=trajectory_digest(records())
                del episode
            row['public_trajectory_sha256']=digest
            if digest in seen or source['partition']=='test' and digest in old_train_hashes:
                row.update(status='duplicate_or_protected',reason='Whole public BO3 trajectory overlaps prior protected source or earlier frozen partition')
            elif source['partition']=='test':
                row.update(status='reserved_test_public_hash_only',private_hand_or_outcome_labels_extracted=False);seen.add(digest)
            else:
                public=resident/'public'/(eid+'.jsonl.gz');targets=resident/'targets'/(eid+'.jsonl.gz')
                if source.get('previous_training'):
                    for key,path in [('public',public),('targets',targets)]:
                        origin=prior_root/original[key]['path'];assert origin.is_file() and origin.stat().st_size==original[key]['bytes'];path.parent.mkdir(parents=True,exist_ok=True);os.link(origin,path);row[key]={**original[key],'path':path.relative_to(root).as_posix()}
                    row['summary']=original['summary'];decks={}
                    with gzip.open(public,'rt',encoding='utf-8') as stream:
                        for line in stream:
                            actor=json.loads(line);decks[actor['seat']]=actor['own_deck']
                            if len(decks)==2:break
                    row['accepted_old_labels_reused']=True
                else:
                    row.update(public=write_gzip(public,(a for a,t in examples),root),targets=write_gzip(targets,(t for a,t in examples),root),summary=summary)
                    decks={a['seat']:a['own_deck'] for a,t in examples}
                assert set(decks)=={0,1};row.update(status='aligned',public_own_decks={str(k):sorted(v) for k,v in decks.items()});seen.add(digest)
            examples=None
        except Exception as exc:row.update(status='rejected',reason=type(exc).__name__+': '+str(exc)[:300],original_source_preserved=True)
        rows.append(row);done.add(eid)
        with journal.open('a',encoding='utf-8') as stream:stream.write(json.dumps(row,separators=(',',':'),ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
        if len(rows)%50==0 or time.monotonic()-last_checkpoint>=60:checkpoint()
    checkpoint();result=report()
    if result['complete']:
        deck_counts=Counter(tuple(d) for v in rows if v['status']=='aligned' and v['partition']=='train' for d in v['public_own_decks'].values())
        prior={'at':utcnow(),'training_only':True,'uses_specific_hidden_opponent_deck':False,'decks':[{'cards':list(deck),'count':count} for deck,count in sorted(deck_counts.items(),key=lambda v:(-v[1],v[0]))]}
        atomic_json(resident/'TRAIN_DECK_PRIOR_FROZEN.json',prior);atomic_json(output/'TRAIN_DECK_PRIOR_FROZEN.json',prior)
        result['minimum_10000_distinct_training_BO3_qualified']=result['aligned_training_BO3']>=10000;result['unique_training_decks']=len(deck_counts)
    atomic_json(output/'metrics.json',result);atomic_json(job/'metrics.json',result)
    # Reconstructible derived shards stay resident for immediate training. Both
    # local and server retain complete original official source bytes.
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for file in output.rglob('*'):
            if file.is_file():archive.write(file,file.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
