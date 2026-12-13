"""Check curated result scope and local source preservation before publication."""
from pathlib import Path
import hashlib,json,re
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
DEST=BASE/'curated-repository'
prepared=json.loads((BASE/'tr12-publication-prepared.local.json').read_text(encoding='utf-8'))
for name,expected in prepared['source_preservation'].items():
    assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
rows=json.loads((DEST/'manifests/curated-files.json').read_text(encoding='utf-8'))
assert len(rows)+1==prepared['public_file_count']
expected={r['path'] for r in rows}|{'manifests/curated-files.json'}
actual={p.relative_to(DEST).as_posix() for p in DEST.rglob('*') if p.is_file() and '.git' not in p.relative_to(DEST).parts}
assert actual==expected,(actual-expected,expected-actual)
links=refs=0
def walk(x):
    global refs
    if isinstance(x,dict):
        if 'path' in x and 'sha256' in x:
            p=DEST/x['path']
            assert p.is_file(),x['path']
            assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256'],x['path']
            refs+=1
        for v in x.values():walk(v)
    elif isinstance(x,list):
        for v in x:walk(v)
for row in prepared['files']:
    p=DEST/row['path'];data=p.read_bytes();text=data.decode('utf-8')
    assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['path']
    assert 'http<private' not in text
    if p.suffix=='.json':walk(json.loads(text))
    if p.suffix=='.md':
        for href in re.findall(r'\[[^\]]*\]\(([^)]+)\)',text):
            if re.match(r'https?://',href) or href.startswith('#'):continue
            assert (p.parent/href.split('#')[0]).exists(),(row['path'],href)
            links+=1
assert (BASE/'FULL_DATA_UPLOAD_CANCELLED.json').is_file()
print(json.dumps({'public_files':len(expected),'changed_files':len(prepared['files']),
    'relative_document_links_verified':links,'JSON_hash_references_verified':refs,
    'authoritative_sources_unchanged':True,'full_data_upload_cancelled':True}))
