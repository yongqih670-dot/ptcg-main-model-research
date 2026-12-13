"""Resume an exact input prefix on the same unstarted DM3 ticket."""
import hashlib
import json
import os
import time

from .io import utcnow


def next_block(stream, size):
    raw = stream.read(size)
    if len(raw) != size:
        raise ValueError('Local shard is shorter than its frozen input cursor')
    return raw


def verify_prefix(stream, size, wanted):
    if not size:
        return
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        data = next_block(stream, min(remaining, 1024**2))
        digest.update(data)
        remaining -= len(data)
    if digest.hexdigest() != wanted:
        raise ValueError('Unstarted remote prefix differs from the local original')


def upload(stream, connect, identity, items, paths, check, progress, pace, output):
    """Reconnect only before start. Preserve the original ticket and net clock."""
    reconnects = 0
    index = 0
    journal = output / 'DM3-INPUT-TRANSPORT.jsonl'

    def log(event, **extra):
        with journal.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps({'at': utcnow(), 'event': event, 'input_index': index, **extra}) + '\n')
            handle.flush()
            os.fsync(handle.fileno())

    try:
        while index < len(items):
            check()
            item = items[index]
            try:
                status = stream.request('begin', {'index': index})
                offset = status['offset']
                if type(offset) is not int or not 0 <= offset <= item['bytes']:
                    raise ValueError('Remote immutable input cursor differs')
                with paths[item['sha256']].open('rb') as local:
                    verify_prefix(local, offset, status.get('prefix_sha256'))
                    if not status.get('committed'):
                        while offset < item['bytes']:
                            check()
                            data = next_block(local, min(4 * 2**20, item['bytes'] - offset))
                            pace.consume(len(data))
                            answer = stream.request('chunk', {'index': index, 'offset': offset,
                                                             'sha256': hashlib.sha256(data).hexdigest()},
                                                    data=data, timeout=50)
                            offset += len(data)
                            if answer != {'index': index, 'offset': offset}:
                                raise ValueError('Remote durable chunk acknowledgement differs')
                            progress('uploading_training_inputs', input_index=index, bytes_done=offset,
                                     bytes_total=item['bytes'], staging_reconnects=reconnects)
                        result = stream.request('commit', {'index': index})
                        if result != {'committed': True, 'index': index, 'sha256': item['sha256']}:
                            raise ValueError('Remote full-file acknowledgement differs')
                    elif offset != item['bytes']:
                        raise ValueError('A committed input must include all original bytes')
                log('full_input_hash_verified', bytes=offset, sha256=item['sha256'],
                    reused_committed_file=bool(status.get('committed')))
                index += 1
            except (OSError, EOFError, TimeoutError) as original:
                stream.close()
                log('pre_service_transport_interrupted', error=type(original).__name__)
                while True:
                    check()
                    if reconnects >= 6:
                        raise RuntimeError('DM3 same-ticket input reconnect limit reached before any GPU start') from original
                    reconnects += 1
                    fresh = None
                    try:
                        fresh = connect(reconnects)
                        attached = fresh.request('DM3_attach_staging', identity)
                        if attached != {'attached_unstarted_staging': True, 'same_run_id': identity['run_id'],
                                        'lease_epoch': identity['lease_epoch']}:
                            raise ValueError('Staging attachment changed the original ticket')
                        stream = fresh
                        log('same_unstarted_ticket_reattached', reconnect_number=reconnects)
                        break
                    except (OSError, EOFError, TimeoutError) as error:
                        if fresh is not None:
                            fresh.close()
                        log('pre_service_connection_failed', reconnect_number=reconnects, error=type(error).__name__)
                        time.sleep(3)
                    except BaseException:
                        if fresh is not None:
                            fresh.close()
                        raise
        return stream
    except BaseException:
        stream.close()
        raise
