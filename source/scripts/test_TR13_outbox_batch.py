"""A recovery transaction scans once and still rejects changed ticket/data."""
from pathlib import Path
import hashlib
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json
from ptcg_lab.archive_outbox import ArchiveOutbox
from ptcg_lab.tr13_scope import AUTH
ROOT=Path(__file__).resolve().parents[1];(ROOT/'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'tmp',prefix='outbox-batch-') as temp:
    root=Path(temp)/'test-run';root.mkdir()
    scope={'authorization':AUTH,'absolute_unique_target':206935,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
        'execution_limit_seconds':5400,'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60}
    ticket={'run_id':root.name,'lease_epoch':1,'mode':'derived_scientific','new_diagnostic_identity':'TR13','TR13_runtime_scope':scope,'padding':'x'*18000}
    atomic_json(root/'ticket.json',ticket);box=ArchiveOutbox(root,root.name,1);refs=[]
    for i in range(60):
        body=('immutable '+str(i)).encode();digest=hashlib.sha256(body).hexdigest();p=root/'objects'/('data-'+digest+'.bin');p.parent.mkdir(exist_ok=True);p.write_bytes(body)
        ref={'path':p.relative_to(root).as_posix(),'sha256':digest,'bytes':len(body)};refs.append(ref)
        if i<50:box.queue(ref['path'],digest)
    box=ArchiveOutbox(root,root.name,1);counts={'ticket':0,'record':0}
    def read(path):
        counts['ticket' if Path(path).name=='ticket.json' else 'record']+=1
        return read_json(path)
    with patch('ptcg_lab.archive_outbox.read_json',side_effect=read):
        box.queue_recovery({'framework_v2':True,'archive_references':refs,'prefix':refs[0],'pending':refs[:5]})
    assert counts=={'ticket':1,'record':50},counts
    assert len(box.records())==60
    p=root/refs[0]['path'];p.write_bytes(b'changed')
    try:box.queue(refs[0]['path'],refs[0]['sha256'])
    except ValueError:pass
    else:raise AssertionError('Changed immutable data accepted')
    ticket['TR13_runtime_scope']['absolute_unique_target']=0;atomic_json(root/'ticket.json',ticket)
    try:box.records()
    except ValueError:pass
    else:raise AssertionError('Changed cached ticket accepted')
print('PASS: one ticket read/one50-record scan per60-reference transaction; mutations rejected')
