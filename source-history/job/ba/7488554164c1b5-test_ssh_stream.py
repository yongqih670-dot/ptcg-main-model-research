import io
import json
import unittest
from ptcg_lab.ssh_stream import read_response


class CountingRaw(io.RawIOBase):
    def __init__(self,data):self.source=io.BytesIO(data);self.read_calls=0
    def readable(self):return True
    def readinto(self,target):
        self.read_calls+=1
        return self.source.readinto(target)


class SSHFrameTests(unittest.TestCase):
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
