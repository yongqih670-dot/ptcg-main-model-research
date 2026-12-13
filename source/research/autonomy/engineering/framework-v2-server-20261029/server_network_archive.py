"""Real outer-run archive ACKs mapped to an isolated fixed-replay namespace."""
import hashlib,os,time
from pathlib import Path
from .archive_ack import ack_body,validate_ack,safe_target
from .archive_prefix import canonical_hash
from .archive_outbox import ArchiveOutbox
from .io import atomic_json

class NetworkTransport:
    def __init__(self,root,outer_job,run_id,epoch,case,reader,*,stop=lambda:None,approved_readonly_source_root=None):
        self.root=Path(root).resolve();self.outer=Path(outer_job).resolve()
        if not self.root.is_relative_to(self.outer):
            if case!='cpu-recovery' or approved_readonly_source_root is None or self.root!=Path(approved_readonly_source_root).resolve():
                raise ValueError('Replay source outside bound read-only/outer job')
        if case not in {'baseline4-0','baseline4-1','candidate4-0','candidate4-1','cpu-recovery'}:raise ValueError('Unregistered replay case')
        self.outbox=ArchiveOutbox(self.outer,run_id,epoch);self.case=case;self.reader=reader;self.stop=stop
        self.stats=dict(objects=0,source_bytes=0,transfer_seconds=0.,real_network_ACKs=0,
            maximum_pending_bytes=0,maximum_pending_objects=0,maximum_ACK_wait_seconds=0.,
            alias_scope='inner fixed-replay identities mapped to actual outer-run durable ACKs')
    def __call__(self,rows,stop):
        began=time.monotonic();queued=[]
        for row in rows:
            stop();self.stop();source=safe_target(self.root,row['object'])
            if source.stat().st_size!=row['bytes'] or self.reader.sha256(source)!=row['sha256']:raise ValueError('Archive source bytes differ')
            relative=f"framework-v2-objects/{self.case}/{row['sha256']}.bin"
            target=safe_target(self.outer,relative);target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                if target.stat().st_size!=row['bytes'] or self.reader.sha256(target)!=row['sha256']:raise ValueError('Immutable alias collision')
            else:
                # A hardlink changes the source inode ctime and can race the
                # learner's identity-bound hash evidence. Publish a paced copy
                # in this separate transfer namespace; never mutate source
                # link metadata while its recovery index is being checked.
                h=hashlib.sha256();count=0
                with self.reader.open(source) as stream,target.open('xb') as output:
                    for block in iter(lambda:stream.read(2**20),b''):
                        stop();self.stop();output.write(block);h.update(block);count+=len(block)
                    output.flush();os.fsync(output.fileno())
                if (h.hexdigest(),count)!=(row['sha256'],row['bytes']):raise ValueError('Paced transfer copy differs')
            # The same immutable SHA is independently checked by the original
            # outbox before the original controller receives full raw bytes.
            record=self.outbox.queue(relative,row['sha256']);queued.append((row,record))
        pending=self.outbox.pending(1)
        self.stats['maximum_pending_bytes']=max(self.stats['maximum_pending_bytes'],pending['pending_bytes'])
        self.stats['maximum_pending_objects']=max(self.stats['maximum_pending_objects'],pending['pending_objects'])
        result=[]
        waiting=time.monotonic();last_observation=0.
        for row,record in queued:
            while True:
                stop();self.stop();ack=self.outbox._ack(record)
                if ack is not None:break
                now=time.monotonic()
                if now-last_observation>=5:
                    atomic_json(self.outer/('framework-v2-network-'+self.case+'.json'),
                        dict(at_unix=time.time(),case=self.case,ACK_wait_seconds=now-waiting,**self.stats))
                    last_observation=now
                time.sleep(.1)
            # No synthetic receive is substituted here. Keep the actual outer
            # durable archive path/storage evidence, while naming the nested
            # deterministic replay owner expected by its unchanged journal.
            body=ack_body(ack)
            body.update(run_id=row['run_id'],lease_epoch=row['lease_epoch'],
                sequence=row['sequence'],object=row['object'])
            translated={**body,'commit_id':canonical_hash(body),'actual_outer_transfer_ACK':ack,
                'namespace_mapping':'same verified bytes; inner replay owner; actual outer archive location'}
            validate_ack(translated,row['run_id'],row['lease_epoch'],row['object'],row['sha256'],row['bytes'],row['sequence'])
            result.append(translated);self.stats['objects']+=1;self.stats['source_bytes']+=row['bytes'];self.stats['real_network_ACKs']+=1
        self.stats['maximum_ACK_wait_seconds']=max(self.stats['maximum_ACK_wait_seconds'],time.monotonic()-waiting)
        self.stats['transfer_seconds']+=time.monotonic()-began
        return result
