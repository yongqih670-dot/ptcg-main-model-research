"""Ticket-bound engineering-only admission around unchanged outbox methods."""
import json,os,re,sys,time
from pathlib import Path
import runtime as r
from ptcg_lab.tr17_outbox import TR17Outbox
from ptcg_lab.io import atomic_json

class EngineeringOutbox(TR17Outbox):
    def __init__(self,root,**kwargs):
        self.binding={'scope':'framework-v4-isolated-acceptance','science_credit':0,'run_id':r.TICKET['case'],'lease_epoch':1,
                      'parent_ticket_sha256':r.sha(r.ROOT.parent/'ticket.json'),'source_manifest_sha256':r.TICKET['manifest_sha256'],
                      'unit':r.TICKET['unit'],'invocation':os.environ['INVOCATION_ID']}
        if Path(root).resolve()!=r.ROOT/r.TICKET['case']:raise ValueError('Engineering writer escaped new case')
        atomic_json(Path(root)/'ticket.json',self.binding)
        super().__init__(root,r.TICKET['case'],1,**kwargs)
        self._priority_rows=[];self.on_recovery_ack=None;self.accepted_ACK_order=[]
    def set_recovery_refs(self,references):
        required={ref['path'] for ref in references}
        self._priority_rows=[row for row in self.records() if row['object'] in required and row['bytes']<=2**20 and self._ack(row) is None]
    def accept_ack(self,ack):
        result=super().accept_ack(ack)
        self.accepted_ACK_order.append(ack['sequence'])
        self._priority_rows=[row for row in self._priority_rows if row['sequence']!=ack['sequence']]
        if self.on_recovery_ack is not None:self.on_recovery_ack()
        return result
    def _allowed(self,relative):
        from ptcg_lab.archive_outbox import IMMUTABLE
        if not (IMMUTABLE.fullmatch(relative) or re.fullmatch(r'objects/(model|tail|data|manifest)-[0-9a-f]{64}\.bin',relative)):return False
        if json.loads((self.root/'ticket.json').read_text())!=self.binding:raise ValueError('Engineering writer ticket replaced')
        if r.sha(r.ROOT.parent/'ticket.json')!=self.binding['parent_ticket_sha256']:raise ValueError('Parent engineering ticket changed')
        if os.environ.get('INVOCATION_ID')!=self.binding['invocation']:raise ValueError('Engineering invocation changed')
        return True

def drain(outbox,keepalive=None):
    if not r.TICKET.get('interactive_archive'):raise ValueError('Actual local archive channel required')
    print(json.dumps({'event':'archive_begin','run_id':outbox.run_id,'epoch':outbox.epoch}),flush=True)
    started=time.monotonic();count=0;last_guard=0
    while True:
        if time.monotonic()-last_guard>2:r.guard(20);last_guard=time.monotonic()
        line=sys.stdin.readline(8192)
        if not line:raise EOFError('Owned archive channel lost; preserve all new objects')
        request=json.loads(line);op=request['op'];args=request['args']
        try:
            if keepalive is not None and op!='archive_done':keepalive()
            if op=='archive_pending':result=outbox.pending(args['limit'])
            elif op=='archive_chunk':result=outbox.chunk(args['object_sequence'],args['offset'],args['count'])
            elif op=='archive_ack':result=outbox.accept_ack(args['ack']);count+=1
            elif op=='archive_done':
                pending=outbox.pending(1)
                if pending['pending_objects']:raise ValueError('Unacknowledged full archive remains')
                result={'complete':True,'ACK_requests':count,'wall_seconds':time.monotonic()-started}
            else:raise ValueError('Unknown engineering archive operation')
            print(json.dumps({'event':'archive_reply','op':op,'result':result,'priority_objects':outbox._priority_rows[:8]}),flush=True)
            if op=='archive_done':return result
        except (ValueError,KeyError) as exc:
            # Explicit malformed-ACK negative checks must not mutate the
            # writer or close an otherwise healthy owned transport session.
            print(json.dumps({'event':'archive_reply','op':op,'error':type(exc).__name__+': '+str(exc)}),flush=True)
