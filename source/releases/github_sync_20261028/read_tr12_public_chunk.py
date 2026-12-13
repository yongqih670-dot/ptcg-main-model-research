"""Emit a bounded portion of a preverified public file for the GitHub API."""
from pathlib import Path
import base64,hashlib,json,sys
BASE=Path(__file__).resolve().parent
p=json.loads((BASE/'tr12-publication-prepared.local.json').read_text(encoding='utf-8'))
if len(sys.argv)==1:
    print(json.dumps(p))
else:
    row=p['files'][int(sys.argv[1])]
    data=(BASE/'curated-repository'/row['path']).read_bytes()
    assert hashlib.sha256(data).hexdigest()==row['sha256']
    value=base64.b64encode(data).decode('ascii')
    start=int(sys.argv[2]);count=32000
    print(json.dumps({'path':row['path'],'chunk':value[start:start+count],
        'next':min(start+count,len(value)),'total':len(value),'git_blob_sha':row['git_blob_sha']}))
