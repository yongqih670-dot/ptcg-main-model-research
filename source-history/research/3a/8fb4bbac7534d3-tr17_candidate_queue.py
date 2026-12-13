"""One writer-call index. Fresh source identity/hash/ACK gates stay in queue()."""
from collections import deque

def fingerprint(row):
    return (row['run_id'],row['lease_epoch'],row['sequence'],row['object'],row['sha256'],row['bytes'],tuple(row['file_identity']))

class RowIndex:
    def __init__(self,rows):
        if len(rows)>4096:raise ValueError('Original outbox metadata bound exceeded')
        self.rows=rows;self.count=len(rows);self.by_name={};self.lookups=0
        for position,row in enumerate(rows):self.by_name.setdefault(row['object'],(row,fingerprint(row),position))
    def find(self,name):
        if len(self.rows)!=self.count:raise ValueError('Outbox list changed outside indexed writer')
        self.lookups+=1;pair=self.by_name.get(name)
        if pair is None:return None
        row,old,position=pair
        if self.rows[position] is not row or fingerprint(row)!=old:raise ValueError('Indexed immutable outbox metadata changed')
        return row
    def appended(self,row):
        if len(self.rows)!=self.count+1 or self.rows[-1] is not row:raise ValueError('Unobserved outbox append')
        self.count+=1
        if self.count>4096:raise ValueError('Original outbox bound exceeded')
        self.by_name.setdefault(row['object'],(row,fingerprint(row),self.count-1))

def queue_recovery(outbox,commit,keepalive):
    rows=outbox.records();index=RowIndex(rows);todo={};ready=deque();result=[]
    def merge(record):
        for ref in [*record['archive_references'],record['prefix'],*record['pending']]:
            old=todo.get(ref['path'])
            if old is not None and old!=ref:raise ValueError('Conflicting immutable archive reference')
            if old is None:todo[ref['path']]=ref;ready.append(ref['path'])
            if len(todo)>4096:raise ValueError('Original outbox metadata bound exceeded')
    merge(commit)
    while ready:
        name=ready.popleft();ref=todo[name]
        if keepalive is not None:
            refreshed=keepalive(max(15.,ref['bytes']/(4*2**20)+30.))
            if refreshed is not None:merge(refreshed)
        result.append(outbox.queue(name,ref['sha256'],_records=rows,_candidate_index=index))
    return result
