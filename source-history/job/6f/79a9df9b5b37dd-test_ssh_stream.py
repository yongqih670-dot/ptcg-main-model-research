import io
import json
import unittest
import tempfile,time
from pathlib import Path
from unittest.mock import MagicMock,patch
from ptcg_lab.ssh_stream import read_response,open_readonly_stream
from ptcg_lab.io import read_json


class CountingRaw(io.RawIOBase):
    def __init__(self,data):self.source=io.BytesIO(data);self.read_calls=0
    def readable(self):return True
    def readinto(self,target):
        self.read_calls+=1
        return self.source.readinto(target)


class SSHFrameTests(unittest.TestCase):
    def test_readonly_preinitialize_close_has_bounded_backoff_and_never_initializes(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder);(out/'server_environment_agent.py').write_bytes(b'# reviewed readonly definitions')
            calls=[];streams=[]
            def connect(*args,**kwargs):
                stream=MagicMock();streams.append(stream);stream.process.returncode=255
                def start(path):
                    if len(streams)<3:
                        with (out/'ssh-stream-errors.log').open('ab') as e:e.write(b'Connection closed by authorized host port22022\n')
                        raise BrokenPipeError()
                stream.start_agent.side_effect=start
                stream.request.side_effect=lambda op,body=None:(calls.append(op) or {'server_unix':time.time()})
                return stream
            with patch('ptcg_lab.ssh_stream.SSHStream',side_effect=connect),patch('ptcg_lab.ssh_stream.time.sleep') as sleep:
                result=open_readonly_stream({},out,out,time.time()+180)
            self.assertEqual(len(streams),3);self.assertEqual(calls,['load_base','clock']);self.assertEqual(sleep.call_count,2)
            self.assertTrue(all(r['job_initialize_sent'] is False for r in read_json(out/'training-connection-attempts.json')))
            streams[0].close.assert_called_once();streams[1].close.assert_called_once()
    def test_readonly_identity_or_clock_error_never_reconnects(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder);(out/'server_environment_agent.py').write_bytes(b'# readonly definitions')
            stream=MagicMock();stream.request.side_effect=RuntimeError('Owned root differs')
            with patch('ptcg_lab.ssh_stream.SSHStream',return_value=stream) as launch:
                with self.assertRaises(RuntimeError):open_readonly_stream({},out,out,time.time()+180)
            self.assertEqual(launch.call_count,1);stream.close.assert_called_once()
    def test_large_evidence_is_framed_with_bounded_bulk_pipe_reads(self):
        value={'sequence':1,'ok':True,'result':'x'*(600*1024)}
        raw=CountingRaw(json.dumps(value).encode()+b'\n'+b'{"sequence":2}\n')
        with io.BufferedReader(raw,buffer_size=64*1024) as stream:
            self.assertEqual(read_response(stream),value)
            self.assertEqual(read_response(stream),{'sequence':2})
            self.assertLess(raw.read_calls,20)
    def test_oversized_or_incomplete_frame_is_never_an_accepted_response(self):
        with self.assertRaises(ValueError):read_response(io.BytesIO(b'x'*101+b'\n'),100)
        with self.assertRaises(EOFError):read_response(io.BytesIO(b'{"ok":true}'))
        with self.assertRaises(EOFError):read_response(io.BytesIO())
