import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest.mock import patch,MagicMock

from ptcg_lab.io import atomic_json,read_json,sha256
from ptcg_lab.server_archive import frame,destination,run,REMOTE,terminal_proven


class ServerArchiveTests(unittest.TestCase):
    def test_collected_unit_requires_prior_identity_and_expired_launch_window(self):
        h={'invocation_id':'a'*32,'start_monotonic':'123'}
        prior={'InvocationID':'a'*32,'ExecMainStartTimestampMonotonic':'123','ActiveState':'active','SubState':'exited'}
        missing={'LoadState':'not-found','ActiveState':'inactive'}
        self.assertFalse(terminal_proven(missing,h,100,prior,150))
        self.assertTrue(terminal_proven(missing,h,100,prior,161))
        self.assertFalse(terminal_proven(missing,h,100,{**prior,'InvocationID':'b'*32},200))
        self.assertFalse(terminal_proven({**prior,'LoadState':'loaded','SubState':'running'},h,100,prior,200))
    def test_frames_and_destination_reject_truncation_and_escape(self):
        with self.assertRaises(ValueError):frame(io.BytesIO(b'{"complete":true}'))
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):destination(Path(directory),'../../outside')
        compile('PARAMETERS={}\n'+REMOTE,'reviewed_read_only_endpoint','exec')
    def exercise(self,corrupt):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'runs/source-run-abcdefghijkl';source.mkdir(parents=True)
            output=root/'runs/archive-run-abcdefghijkl';output.mkdir()
            identity={'unit':'ptcg-hybrid-trial-abcdefgh-24.service'}
            atomic_json(root/'research/autonomy/state.json',{})
            atomic_json(source/'remote-terminal.json',{'identity':identity})
            def encoded(x):return json.dumps(x).encode()+b'\n'
            digest=hashlib.sha256(b'abc').hexdigest()
            payload=encoded({'run_id':source.name,'file_count':2,'bytes':3,'identity':identity})
            payload+=encoded({'path':'checkpoint.pt','bytes':3,'file_identity':[1,2,3,4]})+b'abc'
            payload+=encoded({'path':'checkpoint.pt','bytes':3,'sha256':'0'*64 if corrupt else digest})
            payload+=encoded({'path':'empty.log','bytes':0,'file_identity':[1,3,0,4]})
            payload+=encoded({'path':'empty.log','bytes':0,'sha256':hashlib.sha256(b'').hexdigest()})
            payload+=encoded({'complete':True})
            child=MagicMock();child.stdin.write.side_effect=lambda data:len(data);child.stdout=io.BytesIO(payload)
            child.wait.return_value=0;child.poll.return_value=0
            config={'project_path':str(root),'source_run_id':source.name,'project_id':'test','host':'host','port':22,
                'user':'user','identity_file':'unused-by-mocked-SSH','required_hashes':{'checkpoint.pt':digest},
                'archive_source_sha256':sha256(Path(__file__).resolve().parents[1]/'ptcg_lab/server_archive.py')}
            with patch.dict(os.environ,{'PTCG_JOB_RUN_ID':output.name,'PTCG_JOB_DEADLINE_UNIX':str(time.time()+600)}), \
                 patch('ptcg_lab.server_archive.subprocess.Popen',return_value=child), \
                 patch('ptcg_lab.server_archive.ssh_command',return_value=['mocked-authorized-ssh']):
                if corrupt:
                    with self.assertRaises(ValueError):run(config,output)
                    self.assertFalse((output/'archive/checkpoint.pt').exists())
                    self.assertEqual((output/'archive/checkpoint.pt.incoming').read_bytes(),b'abc')
                else:
                    run(config,output)
                    self.assertTrue(read_json(output/'metrics.json')['complete'])
                    self.assertEqual((output/'archive/checkpoint.pt').read_bytes(),b'abc')
                    self.assertEqual((output/'archive/empty.log').read_bytes(),b'')
    def test_binary_and_empty_files_are_durable_and_hash_verified(self):self.exercise(False)
    def test_wrong_hash_keeps_partial_and_never_publishes(self):self.exercise(True)
