import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from ptcg_lab.io import atomic_json,read_json,sha256
import scripts.run_experiment as runner


class SnapshotClosure(unittest.TestCase):
    def test_complete_code_and_used_policy_assets_hash_equal_unused_archives_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for directory in ('ptcg_lab','scripts','tests','agents/used','agents/unused'):
                folder=root/directory;folder.mkdir(parents=True,exist_ok=True);(folder/'bytes').write_bytes(directory.encode())
            run=root/'run';run.mkdir()
            atomic_json(run/'config.json',{'forward_phase':'PB1','job_kind':'evaluation','matchups':[
                {'candidate':{'path':'agents/used'},'reference':{'path':'agents/used'}}]})
            with patch.object(runner,'ROOT',root):manifest=runner.snapshot(run)
            normalized={k.replace('\\','/'):v for k,v in manifest.items()}
            self.assertIn('agents/used/bytes',normalized)
            self.assertNotIn('agents/unused/bytes',normalized)
            for directory in ('ptcg_lab','scripts','tests','agents/used'):
                self.assertEqual(sha256(root/directory/'bytes'),sha256(run/'source'/directory/'bytes'))
            self.assertTrue((root/'agents/unused/bytes').exists())
            self.assertTrue(read_json(run/'source-snapshot-scope.json')['all_referenced_model_deck_code_and_data_bytes_copied'])

    def test_outside_agent_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'agents').mkdir();run=root/'run';run.mkdir()
            atomic_json(run/'config.json',{'forward_phase':'PB1','job_kind':'evaluation','matchups':[
                {'candidate':{'path':'scripts'},'reference':{'path':'agents/used'}}]})
            with patch.object(runner,'ROOT',root),self.assertRaises(ValueError):runner.snapshot(run)


if __name__=='__main__':unittest.main()
