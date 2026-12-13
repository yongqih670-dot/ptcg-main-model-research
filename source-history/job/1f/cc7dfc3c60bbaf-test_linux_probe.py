import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from ptcg_lab.io import sha256
from ptcg_lab.linux_probe import (MARKER, QEMU_SHA512, checked_download, guest_script,
                                  make_payload, result_from_serial, safe_payload_name, verify_runtime_files)
from scripts.run_experiment import compute_kind, validate_config_access, validate_cycle_open


class LinuxProbeTests(unittest.TestCase):
    def test_output_must_be_linux_unique_and_bound_to_job_and_archive(self):
        row={'nonce':'n','run_id':'r','archive_sha256':'a','platform':'Linux'}
        def line(x): return MARKER+base64.b64encode(json.dumps(x).encode()).decode()
        self.assertEqual(result_from_serial('noise\n'+line(row),'n','r','a'),row)
        for bad in [line(row)+'\n'+line(row),line(dict(row,platform='Windows')),line(dict(row,run_id='other')),line(dict(row,archive_sha256='other')),line(dict(row,nonce='old'))]:
            with self.assertRaises(ValueError): result_from_serial(bad,'n','r','a')

    def test_payload_is_allowlisted_and_includes_embeddings(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ['ptcg_lab/io.py','agents/a/model.pt','agents/a/data/embed_pca.npz','agents/b/main.py','secret.txt','agents/holdout/model.pt']:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(name.encode())
            archive=root/'submission.tar.gz';archive.write_bytes(b'fake package for payload boundary test')
            config={'probe':{'candidate':{'path':'agents/a'},'reference':{'path':'agents/b'},'archive_path':str(archive),'archive_sha256':sha256(archive)}}
            data,identity=make_payload(root,config,'run',123)
            with zipfile.ZipFile(io.BytesIO(data)) as z: names=z.namelist()
            self.assertIn('source/agents/a/data/embed_pca.npz',names)
            self.assertNotIn('secret.txt',names);self.assertNotIn('source/agents/holdout/model.pt',names)
            self.assertEqual(identity['run_id'],'run')
            config['probe']['candidate']['path']='agents/../../secret'
            with self.assertRaises(ValueError):make_payload(root,config,'run',123)

    def test_corrupt_cached_binary_is_rejected_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'binary';p.write_bytes(b'corrupted')
            with patch('urllib.request.urlopen',side_effect=AssertionError('must not fetch')):
                with self.assertRaises(ValueError):checked_download('https://example.invalid',p,'sha256','0'*64,100,100)

    def test_runtime_resume_rejects_changed_or_extra_library(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);p=root/'lib.dll';p.write_bytes(b'original')
            receipt={'installer_sha512':QEMU_SHA512,'files':{'lib.dll':sha256(p)}}
            verify_runtime_files(root,receipt)
            p.write_bytes(b'changed')
            with self.assertRaises(ValueError):verify_runtime_files(root,receipt)
            p.write_bytes(b'original');(root/'extra.dll').write_bytes(b'extra')
            with self.assertRaises(ValueError):verify_runtime_files(root,receipt)

    def test_guest_code_compiles_and_enforces_absolute_deadline(self):
        text=guest_script('http://192.0.2.1:1234/','digest','nonce','run','archive',1234567)
        compile(text,'guest-script','exec')
        self.assertIn("C['deadline']-time.time()-90",text)
        self.assertIn("get('linux_execution_observed')",text)
        self.assertIn("get('cpu_only_observed')",text)

    def test_linux_cannot_escape_runner_or_holdout_guards(self):
        config={'job_kind':'linux_probe','workers':1,'probe':{'candidate':{'path':'agents/holdout/model'}}}
        self.assertEqual(compute_kind(config),'cpu')
        with self.assertRaises(ValueError):validate_config_access(config,{'execution':{'cpu_workers_max':12}},False)
        with self.assertRaises(RuntimeError):validate_cycle_open({'status':'plateau'})
        for name in ['../x','/x','C:/x','a\\x','a/../b','a//b']:
            self.assertFalse(safe_payload_name(name))


if __name__=='__main__':unittest.main()
