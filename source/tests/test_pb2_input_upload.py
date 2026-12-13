import hashlib
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import pb2_remote_transport as transport


class UploadTests(unittest.TestCase):
    def exercise(self, prefix, mismatch=False):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);run=root/'runs'/'new_job';run.mkdir(parents=True)
            old=root/'runs'/'old_job';old.mkdir();archive=old/'frozen-inputs.zip'
            contents=bytes(range(256))*100;archive.write_bytes(contents)
            remote=bytearray(contents[:prefix]);calls=[];transfers=[]
            if mismatch and remote:remote[0]^=1
            def rpc(code,timeout=45,retry_safe=False):
                compile(code,'<test-rpc>','exec');calls.append((code,retry_safe))
                if 'prepared_job' in code:return {'prepared_job':'/owned/jobs/new_job'}
                if 'linked_verified_original_bytes' in code:return {'linked_verified_original_bytes':True}
                return {'bytes':len(remote),'sha256':hashlib.sha256(remote).hexdigest()}
            class Input:
                def write(self,batch):transfers.append(batch);remote.extend(contents[len(remote):])
                def close(self):pass
            class Child:
                stdin=Input();returncode=0
                def poll(self):return 0
            with patch.object(transport,'ssh_command',return_value=['ssh','-T','-p','22022','project_user@192.0.2.1']),patch.object(transport.subprocess,'Popen',return_value=Child()),patch.dict(os.environ,PTCG_PB2_DEADLINE=str(time.time()+2000)):
                transport.upload_inputs({},run,archive,'/owned','project',rpc,resume_job='old_job')
            self.assertEqual(bytes(remote),contents)
            self.assertEqual(len(transfers),int(prefix<len(contents)))
            if transfers:
                verb=b'reput ' if prefix else b'put '
                self.assertIn(verb+b'runs/old_job/frozen-inputs.zip /owned/jobs/old_job/inputs.zip',transfers[0])
            self.assertTrue((run/'INPUT_TRANSFER.json').exists())
            self.assertIn('os.link',calls[-1][0])

    def test_resume_original_partial_bytes(self):self.exercise(16384)
    def test_full_original_upload_reuses_without_transfer(self):self.exercise(25600)
    def test_empty_upload(self):self.exercise(0)
    def test_different_prefix_rejected(self):
        with self.assertRaisesRegex(AssertionError,'prefix differs'):self.exercise(16384,True)


if __name__=='__main__':unittest.main()
