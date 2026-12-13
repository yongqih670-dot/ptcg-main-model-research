"""One SSH process with bounded JSON frames and explicit binary chunk lengths."""
import json
from pathlib import Path
import queue
import shlex
import subprocess
import threading
import time

from .server_boundary_audit import ssh_command


class SSHStream:
    def __init__(self,config,agent_path,error_log,deadline):
        self.deadline=deadline;self.sequence=0;self.answers=queue.Queue(maxsize=4)
        bootstrap='import sys,hashlib;_ptcg_code=sys.stdin.buffer.read(int(sys.stdin.buffer.readline()));PTCG_AGENT_SHA256=hashlib.sha256(_ptcg_code).hexdigest();exec(compile(_ptcg_code,"ptcg_owned_agent","exec"))'
        command=ssh_command(config)[:-3]+['/usr/bin/python3','-u','-B','-c',shlex.quote(bootstrap)]
        self.errors=Path(error_log).open('ab')
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.errors,bufsize=0)
        def reader():
            try:
                while True:
                    line=self.process.stdout.readline(2*1024**2+1)
                    if not line:raise EOFError('Persistent SSH stream closed')
                    if len(line)>2*1024**2:raise ValueError('Oversized SSH response')
                    self.answers.put(json.loads(line))
            except Exception as exc:self.answers.put(exc)
        self.reader=threading.Thread(target=reader,daemon=True);self.reader.start()
        code=Path(agent_path).read_bytes()
        self._write(str(len(code)).encode()+b'\n');self._write(code);self.process.stdin.flush()
    def _write(self,data):
        view=memoryview(data)
        while view:
            if time.time()>self.deadline-10:raise TimeoutError('SSH write deadline')
            written=self.process.stdin.write(view)
            if not written:raise EOFError('SSH stdin closed')
            view=view[written:]
    def request(self,operation,body=None,data=None,timeout=30):
        self.sequence+=1;message={'sequence':self.sequence,'operation':operation,**(body or {})}
        if data is not None:message['binary_bytes']=len(data)
        encoded=json.dumps(message,separators=(',',':')).encode()+b'\n'
        if len(encoded)>1024**2:raise ValueError('Oversized SSH request')
        self._write(encoded)
        if data is not None:self._write(data)
        self.process.stdin.flush()
        remaining=min(timeout,self.deadline-time.time()-10)
        if remaining<=0:raise TimeoutError('SSH response deadline')
        result=self.answers.get(timeout=remaining)
        if isinstance(result,Exception):raise result
        if result.get('sequence')!=self.sequence:raise ValueError('SSH response sequence differs')
        if not result.get('ok'):raise RuntimeError('Owned remote operation failed: '+result.get('error','unknown'))
        return result['result']
    def close(self):
        if self.process.poll() is None:
            try:self.process.stdin.close();self.process.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):self.process.terminate()
        if self.process.poll() is None:
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=5)
        self.errors.close()
