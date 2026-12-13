from pathlib import Path
import ast, json, re, hashlib, time
HERE=Path(__file__).resolve().parent;REPO=HERE/'repository'
rows=json.loads((REPO/'manifests/source-files.json').read_text(encoding='utf-8'))
errors=[];findings=[];counts={};parsed=0
secret=re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----|["\'](?:password|api_key|access_token|client_secret)["\']\s*[:=]\s*["\'][A-Za-z0-9_+/=.-]{20,}["\'])')
for r in rows:
    p=REPO/r['path'];b=p.read_bytes()
    if hashlib.sha256(b).hexdigest()!=r['export_sha256']:errors.append({'path':r['path'],'reason':'hash_changed'})
    if secret.search(b):findings.append({'path':r['path'],'reason':'credential_pattern'})
    if any(x in b for x in (b'C:/Users/project_user',b'C:/Users/project_user',b'/project_user/',b'project_user@')):findings.append({'path':r['path'],'reason':'private_identity_pattern'})
    top=r['path'].split('/')[0];counts[top]=counts.get(top,0)+1
    if p.suffix=='.py':
        try:ast.parse(b.decode('utf-8-sig'),filename=r['path']);parsed+=1
        except (SyntaxError,UnicodeError) as e:errors.append({'path':r['path'],'reason':'syntax','line':getattr(e,'lineno',None)})
report={'at_unix':time.time(),'manifest_files':len(rows),'counts':counts,'python_files_syntax_checked':parsed,'errors':errors,'privacy_findings':findings,'executed_model_code':False,'no_remote_upload':True}
(HERE/'export-audit.local.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
