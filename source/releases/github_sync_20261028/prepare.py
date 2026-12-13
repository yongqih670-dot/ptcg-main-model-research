"""Prepare a separate, sanitized research publication; no live-state writes."""
from pathlib import Path
from collections import Counter
import os, json, hashlib, re, time, shutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
if os.name=='nt': ROOT=Path('\\\\?\\'+str(ROOT))
REPO=HERE/'repository'
REPO.mkdir(exist_ok=True)
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(b): return hashlib.sha256(b).hexdigest()
def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
inv=read(HERE/'inventory.local.json'); active=inv['active_run']; start=time.time()
cfg=read(ROOT/'configs/TR12/segment-002.json')
replacements={str(cfg[k]):v for k,v in {
    'host':'TRAINING_HOST','user':'TRAINING_USER','identity_file':'SSH_IDENTITY_FILE',
    'project_path':'PROJECT_ROOT','server_project_root':'SERVER_PROJECT_ROOT',
    'project_id':'PROJECT_ID','gpu_uuid':'AUTHORIZED_GPU_UUID'}.items() if cfg.get(k)}
replacements.update({'C:/Users/project_user':'LOCAL_USER_HOME','C:/Users/project_user':'LOCAL_USER_HOME',
                     'D:/project':'PROJECT_ROOT','D:/project':'PROJECT_ROOT',
                     '/srv/storage2/project_user/ptcg-hybrid-v3':'SERVER_PROJECT_ROOT',
                     '/srv/storage1/project_user':'OLD_READONLY_ROOT'})
secret=re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----)')
def sanitize(text):
    for old,new in sorted(replacements.items(),key=lambda x:len(x[0]),reverse=True):
        text=text.replace(old.replace('\\','\\\\'),new).replace(old,new)
    text=re.sub(r'(?i)(?:[A-Z]:[\\/]+Users[\\/]+)[^\\/\s"\']+', 'LOCAL_USER_HOME', text)
    text=re.sub(r'(?<![\w.])(?:10\.(?:\d{1,3}\.){2}\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\w.])','PRIVATE_HOST',text)
    return text
def excluded(p):
    low=p.lower()
    return any(x in low.split('/') for x in ('holdout','.ssh','.kaggle','wheels','wheelhouse','tools','.git')) or any(x in low for x in ('final_pool','final-pool','final_holdout','final-holdout')) or Path(p).suffix in ('.pem','.key','.env')
text_ext={'.py','.json','.jsonl','.md','.txt','.lock','.toml','.yml','.yaml','.ps1','.sh','.csv','.html'}
manifest=[]; pending=[]; candidates=[]; expected={}
# Exact archive bindings, including the five completed TR03 batches.
for row in inv['files']:
    rel=row['path']; p=ROOT/rel
    if rel.endswith('.json') and ('/acks/' in rel or '/entries/' in rel):
        try:
            d=read(p)
            if '/acks/' in rel and 'archive_relative' in d:
                ar=p.parents[2]/d['archive_relative']; storage=d.get('storage',{})
                expected[ar.relative_to(ROOT).as_posix()]={'sha256':d['sha256'],'bytes':d['bytes'],'codec':'gzip' if storage else 'raw','encoded_sha256':storage.get('sha256'),'proof_path':rel,'proof_sha256':sha(p.read_bytes()),'source_run_id':d['run_id'],'source_object':d['object']}
            for r in d.get('rows',[]):
                if r.get('retained_source',{}).get('kind')=='local_exact_gzip':
                    st=r['retained_source']; expected[st['path']]={'sha256':r['sha256'],'bytes':r['bytes'],'codec':'gzip','encoded_sha256':st['sha256'],'proof_path':rel,'proof_sha256':sha(p.read_bytes()),'source_run_id':r['target'].split('/')[1],'source_object':'/'.join(r['target'].split('/')[2:])}
        except (ValueError,OSError,KeyError): pending.append({'path':rel,'reason':'archive_binding_unreadable'})

for row in inv['files']:
    rel=row['path'];parts=rel.split('/');p=ROOT/rel;ext=p.suffix.lower()
    if excluded(rel): continue
    if parts[0]=='runs' and ('source' in parts[2:] or any(t in parts[2:] for t in ('fragments','owned-workspace','cache','chunks'))): continue
    if parts[0]=='research' and any(t in parts for t in ('goal-revisions','local_branch','continuation-history','continuations')): continue
    if row['bytes']>2*2**30:
        pending.append({'path':rel,'reason':'large_original_requires_explicit_partition'});continue
    live=parts[0]=='runs' and parts[1]==active
    if live and rel not in expected and '/acks/' not in rel:
        pending.append({'path':rel,'reason':'active_mutable_or_not_ACKed_at_cutoff'});continue
    isdata=(parts[0]=='runs' and (rel in expected or ext in ('.pt','.npz','.npy','.cbm','.gz','.jsonl') or any(x in parts[2:] for x in ('series','replays','episodes','trajectories','rollouts','archive','recovery-source','history-delta')))) or (parts[0]=='agents' and ext not in text_ext and p.name!='LICENSE') or (parts[0]=='data')
    # Original downloaded notebook bundles and package archives are dependencies,
    # not additional training samples. The MIT source bundle is included below.
    if parts[0]=='research' and parts[1]=='public_sources' and ext in ('.pt','.npz','.npy'):
        isdata=True
    if isdata:
        candidates.append({**row,**expected.get(rel,{}),'codec':expected.get(rel,{}).get('codec','gzip' if ext=='.gz' else 'raw')})
        continue
    source=parts[0] in ('ptcg_lab','scripts','tests','configs','agents','research')
    report=parts[0]=='runs' and (len(parts)==3 or parts[2] in ('receipts','entries'))
    if (source or report) and (ext in text_ext or p.name in ('LICENSE','NOTICE')) and row['bytes']<=16*2**20:
        try:
            b=p.read_bytes()
            if secret.search(b):
                pending.append({'path':rel,'reason':'credential_pattern_requires_review'});continue
            content=sanitize(b.decode('utf-8-sig'))
            dest=rel if source else 'evidence/'+rel
            if rel=='research/autonomy/state.json': dest='evidence/snapshot-state.json'
            if rel=='research/autonomy/latest-continuation.json': dest='evidence/snapshot-continuation.json'
            target=REPO/dest;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(content,encoding='utf-8',newline='')
            manifest.append({'path':dest,'source_path':rel,'source_sha256':sha(b),'export_sha256':sha(target.read_bytes()),'bytes':target.stat().st_size,'sanitized':content.encode()!=b})
        except (UnicodeError,OSError): pending.append({'path':rel,'reason':'non_UTF8_or_unreadable_text'})

# Add original public baseline's MIT license and exact source/provenance already
# covered by agents/research selection. No project-wide license is invented.
save(HERE/'data-candidates.local.json',{'cutoff_unix':inv['cutoff_unix'],'active_run':active,'files':candidates})
save(REPO/'manifests/source-files.json',manifest)
save(REPO/'manifests/pending.json',pending)
state=read(ROOT/'research/autonomy/state.json');clock=read(ROOT/'runs'/active/'active-clock-local-01.json')
save(REPO/'evidence/live-cutoff.json',{'at_unix':time.time(),'active_run_id':active,'state_status':state['status'],'active_job':state['active_job'],'budget_used':state['budget_used'],'active_clock':clock,'not_terminal':True})
save(HERE/'preparation.local.json',{'started_unix':start,'ended_unix':time.time(),'code_report_files':len(manifest),'code_report_bytes':sum(x['bytes'] for x in manifest),'candidate_files':len(candidates),'candidate_logical_bytes':sum(x['bytes'] for x in candidates),'pending_files':len(pending),'no_live_files_modified':True,'protected_pool_contents_read':False,'remote_created':False,'remote_uploaded_bytes':0})
print((HERE/'preparation.local.json').read_text(encoding='utf-8'))
