"""At most three read-only SSH initializations; never retry a delivered packet.

The remote bootstrap prints READY before reading a job packet or writing files.
Only client_time is refreshed after READY; case IDs, manifests and deadlines are
unchanged. Every second remains inside the original job's wall-time charge.
"""
import argparse,hashlib,json,os,pathlib,queue,subprocess,sys,threading,time
MARKER=b'PTCG_V10_READONLY_AUTHENTICATED_READY\n'

def write_all(stream,data):
    offset=0
    while offset<len(data):
        amount=stream.write(data[offset:])
        if amount is None or amount<=0:raise BrokenPipeError('Forwarding pipe closed')
        offset+=amount
    stream.flush()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',required=True);parser.add_argument('--deadline',type=float,required=True);parser.add_argument('command',nargs=argparse.REMAINDER);args=parser.parse_args()
    command=args.command[1:] if args.command[:1]==['--'] else args.command
    if not command:raise ValueError('One explicit SSH command required')
    folder=pathlib.Path(args.output_dir);folder.mkdir(exist_ok=True)
    pending=bytearray()
    while b'\n' not in pending:
        block=os.read(sys.stdin.fileno(),65536)
        if not block:raise ValueError('Initial packet ended before newline')
        pending.extend(block)
        if b'\n' not in pending and len(pending)>16*2**20:raise ValueError('Initial JSON line too large')
    boundary=pending.index(b'\n')+1;first=bytes(pending[:boundary]);carry=bytes(pending[boundary:])
    if len(first)>16*2**20 or not first.endswith(b'\n'):raise ValueError('Bounded initial JSON line required')
    packet=json.loads(first);initial_clock=packet['client_time'];began=time.monotonic();child=None;delivered=False
    deadline=min(args.deadline,time.time()+30)
    for attempt in range(1,4):
        if time.time()>=deadline:raise TimeoutError('Original preinitialization/startup budget exhausted')
        event={'attempt':attempt,'started_unix':time.time(),'packet_delivered':False,'server_job_writes_possible':False}
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        tail=bytearray();outcome=queue.Queue()
        def stderr_copy(proc=child,number=attempt,buffer=tail):
            with (folder/f'SSH_PREINITIALIZE-{number}.stderr').open('xb') as handle:
                while block:=proc.stderr.read(4096):
                    handle.write(block);buffer.extend(block)
                    if len(buffer)>32768:del buffer[:-32768]
        error_reader=threading.Thread(target=stderr_copy,daemon=True);error_reader.start()
        def initial_stdout(proc=child,result=outcome):
            try:result.put(proc.stdout.readline(128))
            except BaseException as error:result.put(error)
        initial_reader=threading.Thread(target=initial_stdout,daemon=True);initial_reader.start()
        try:ready=outcome.get(timeout=max(.01,min(10,deadline-time.time())))
        except queue.Empty:ready=None
        if ready in (MARKER,MARKER.replace(b'\n',b'\r\n')) and time.time()<deadline:
            # This is transport clock binding, never a runtime/deadline extension.
            packet['client_time']=time.time();sent=(json.dumps(packet,separators=(',',':'))+'\n').encode()
            event.update(ready_unix=time.time(),packet_delivered=True,server_job_writes_possible=True,
                         original_client_time=initial_clock,bound_client_time=packet['client_time'],
                         original_packet_sha256=hashlib.sha256(first).hexdigest(),sent_packet_sha256=hashlib.sha256(sent).hexdigest(),
                         only_JSON_field_changed='client_time',case=packet.get('case'),manifest_sha256=packet.get('manifest_sha256'),
                         original_end_to_end_deadline_unix=packet.get('end_to_end_deadline_unix'))
            with (folder/f'SSH_PREINITIALIZE-{attempt}.json').open('x') as handle:json.dump(event,handle,indent=2)
            delivered=True;input_error=None
            try:
                write_all(child.stdin,sent)
                if carry:write_all(child.stdin,carry)
            except (BrokenPipeError,OSError,ValueError) as error:
                input_error={'type':type(error).__name__,'error':str(error)}
            def forward_input():
                try:
                    while block:=os.read(sys.stdin.fileno(),65536):write_all(child.stdin,block)
                    child.stdin.close()
                except (BrokenPipeError,OSError,ValueError):pass
            if input_error is None:
                sender=threading.Thread(target=forward_input,daemon=True);sender.start()
            try:
                while block:=child.stdout.read(65536):write_all(sys.stdout.buffer,block)
                returncode=child.wait();error_reader.join(timeout=2)
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=2)
            # An error here can follow real positive work. There is NEVER retry.
            with (folder/'SSH_PREINITIALIZE_DELIVERED_TERMINAL.json').open('x') as handle:json.dump({'native_returncode':returncode,'input_error':input_error,'packet_delivered':True,'retries_after_delivery':0,'seconds':time.monotonic()-began},handle,indent=2)
            return returncode or (1 if input_error else 0)
        if child.poll() is None:child.terminate()
        try:child.wait(timeout=2)
        except subprocess.TimeoutExpired:child.kill();child.wait(timeout=2)
        initial_reader.join(timeout=1);error_reader.join(timeout=1)
        error=bytes(tail).decode(errors='replace')
        event.update(returncode=child.returncode,initial_stdout_repr=repr(ready),stderr_tail=error,ended_unix=time.time())
        with (folder/f'SSH_PREINITIALIZE-{attempt}.json').open('x') as handle:json.dump(event,handle,indent=2)
        retry=(child.returncode==255 and not ready and ('Exceeded MaxStartups' in error or 'Connection closed' in error))
        if not retry or attempt==3:
            sys.stderr.write(error[-4000:]);return child.returncode or 1
        time.sleep(max(0,min(3,deadline-time.time())))
    raise AssertionError('Unreachable bounded loop')

if __name__=='__main__':raise SystemExit(main())
