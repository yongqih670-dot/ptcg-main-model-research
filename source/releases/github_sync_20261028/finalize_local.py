from pathlib import Path
import json, re, hashlib, time, subprocess, ast, gzip, zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];REPO=HERE/'repository'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(b):return hashlib.sha256(b).hexdigest()
cfg=read(ROOT/'configs/TR12/segment-002.json')
private={str(cfg[k]):v for k,v in {'host':'TRAINING_HOST','user':'TRAINING_USER','identity_file':'SSH_IDENTITY_FILE','project_path':'PROJECT_ROOT','server_project_root':'SERVER_PROJECT_ROOT'}.items() if cfg.get(k)}
secret=re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----)')
pending=read(REPO/'manifests/data-pending.json');sanitized=[]
for row in pending['failures']:
    if row['reason']!='private_endpoint_or_credential_pattern_pending_review':continue
    raw=(ROOT/row['path']).read_bytes()
    if secret.search(raw):raise ValueError('Actual credential requires exclusion')
    text=raw.decode('utf-8')
    for old,new in sorted(private.items(),key=lambda v:len(v[0]),reverse=True):text=text.replace(old.replace('\\','\\\\'),new).replace(old,new)
    dest='evidence/sanitized/'+row['path'];target=REPO/dest;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text,encoding='utf-8')
    sanitized.append({'source_path':row['path'],'source_sha256':sha(raw),'export_path':dest,'export_sha256':sha(target.read_bytes()),'raw_withheld_reason':'private_training_endpoint','original_bytes_modified':False})
save(REPO/'manifests/sanitized-evidence.json',sanitized)
errors=[];repo_rows=[];python_files=0
for p in sorted(REPO.rglob('*')):
    if not p.is_file() or '.git' in p.parts:continue
    rel=p.relative_to(REPO).as_posix();b=p.read_bytes()
    if secret.search(b):errors.append({'path':rel,'reason':'credential_pattern'})
    if p.suffix in ('.json','.jsonl','.md','.txt','.py','.html','.ps1','.sh','.toml','.yaml','.yml','.lock'):
        if str(cfg['host']).encode() in b:errors.append({'path':rel,'reason':'private_host'})
    if p.suffix=='.py':
        try:ast.parse(b.decode('utf-8-sig'));python_files+=1
        except SyntaxError as e:errors.append({'path':rel,'reason':'syntax','line':e.lineno})
    if p.suffix=='.zip':
        with zipfile.ZipFile(p) as z:
            for name in z.namelist():
                if name.endswith(('.json','.py','.txt','.html','.md','.sh','.ps1')):
                    data=z.read(name)
                    if secret.search(data) or str(cfg['host']).encode() in data:errors.append({'path':rel+'!'+name,'reason':'private_pattern_in_zip'})
    repo_rows.append({'path':rel,'bytes':len(b),'sha256':sha(b)})
audit={'at_unix':time.time(),'files':len(repo_rows),'bytes':sum(r['bytes'] for r in repo_rows),'syntax_checked_python_files':python_files,'errors':errors,'source_originals_unchanged':True}
save(HERE/'final-export-audit.local.json',audit)
if errors:print(json.dumps(audit,indent=2));raise SystemExit(1)
save(REPO/'manifests/publication-file-list.json',repo_rows)
# Commit only enumerated prepared files. No add-all against the live project.
paths=sorted(p.relative_to(REPO).as_posix() for p in REPO.rglob('*') if p.is_file() and '.git' not in p.parts)
(HERE/'git-paths.local.bin').write_bytes(b''.join(p.encode('utf-8')+b'\0' for p in paths))
def git(*args):
    result=subprocess.run(['git',*args],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace',timeout=120)
    if result.returncode:raise RuntimeError(result.stderr[:1000])
    return result.stdout.strip()
if not (REPO/'.git').exists():git('init','-b','main')
git('config','core.autocrlf','false')
git('add','--pathspec-from-file='+str(HERE/'git-paths.local.bin'),'--pathspec-file-nul')
git('-c','user.name=yongqih670-dot','-c','user.email=research@example.invalid','commit','-m','Archive verified PTCG research framework, data manifests and TR12 cutoff')
commit=git('rev-parse','HEAD');git('bundle','create',str(HERE/'ptcg-main-model-research.bundle'),'--all')
receipt={'at_unix':time.time(),'status':'local_verified_snapshot_remote_not_created','repository_created':False,'remote_commit':None,'uploaded_bytes':0,'local_commit':commit,'tracked_files':len(paths),'source_audit':audit,'data':read(HERE/'pack-summary.local.json'),'release_assets':read(REPO/'manifests/release-assets.json'),'unpublished_reasons':read(REPO/'manifests/sync-receipt.json')['blockers'],'sanitized_private_evidence':sanitized,'live_training_check':read(HERE/'live-controller-check.local.json')}
save(HERE/'SYNC_RECEIPT.json',receipt)
print(json.dumps({'local_commit':commit,'tracked_files':len(paths),'files_bytes':audit['bytes'],'syntax_checked':python_files,'privacy_errors':len(errors),'remote_uploaded_bytes':0},indent=2))
