"""Exercise preparation -> immutable native checkpoints -> fenced outbox."""
import copy
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import torch
from ptcg_lab.io import atomic_json, read_json, sha256
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.pb1_prepare import prepare, ENGINE_SHA
from ptcg_lab.pb1_outbox import PB1Outbox
from ptcg_lab.framework_v2_training import NativeCheckpoints
from ptcg_lab.archive_state import initial_state


class InitialArchive(unittest.TestCase):
    def test_original_alias_is_rejected_but_both_complete_immutable_points_queue(self):
        project = Path(__file__).resolve().parents[1]
        manifest = read_json(project/'runs/20261109T211721Z_pb1-joint-supervised-003_b2214c/remote-training-manifest.json')
        manifest = copy.deepcopy(manifest)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root/'owned'
            inputs = job/'control/inputs'
            inputs.mkdir(parents=True)
            # Small tensors keep this a CPU transport test, without claiming
            # full-model numerical or GPU acceptance.
            value = dict(PB1_role='BC', PB1_arm='BC', version=0, updates=[],
                trained_decisions=0, next_series_id=0, partial_ppo=None,
                parent_lineage_effective_unique=939244, inherited_pending_remaining=0,
                model={'weight':torch.arange(4,dtype=torch.float32)}, optimizer={'state':{},'param_groups':[]},
                rng={'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]})
            atomic_torch_save(inputs/'PB1-fork.pt',value,replace=False)
            manifest['PB1_fork_input']={'sha256':sha256(inputs/'PB1-fork.pt'),'bytes':(inputs/'PB1-fork.pt').stat().st_size}
            ticket=dict(run_id=job.name,lease_epoch=1,workspace_hard_max_bytes=2**30,
                mode=manifest['mode'],new_diagnostic_identity='PB1',TR13_runtime_scope=manifest['TR13_runtime_scope'])
            atomic_json(job/'ticket.json',ticket)
            # The server's OS ownership/capacity gate is exercised by real
            # engineering; this test replaces only that external admission.
            with patch('ptcg_lab.server_workspace.admit'):
                config=prepare(root,job,ticket,manifest,ENGINE_SHA)
            spec=config['archive_restore']
            self.assertRegex(spec['prefix_path'],r'^checkpoint-commits/objects/prefix-[a-f0-9]{64}\.json$')
            self.assertEqual(sha256(job/'archive-prefix.json'),sha256(job/spec['prefix_path']))
            league={'snapshots':[]}
            value.update(archive_state=initial_state(read_json(job/spec['prefix_path']),spec['prefix_sha256']),
                         archive_origin_prefix_sha256=spec['prefix_sha256'])
            backend=NativeCheckpoints(job,1,manifest['framework_v2_checkpoint_cadence'],capacity_root=root,hard_bytes=2**30)
            try:
                box=PB1Outbox(job,job.name,1,hash_evidence=backend.objects.evidence)
                with self.assertRaises(ValueError):
                    box.queue('archive-prefix.json',spec['prefix_sha256'])
                for _ in range(2):
                    recovery=backend.save(value,spec,league,model_revision=0)
                    box.queue_recovery(recovery)
                index=read_json(job/'recovery-v2.json')
                self.assertEqual(len(index['points']),2)
                queued={row['object']:row['sha256'] for row in box.records()}
                for ref in backend.bridge.checkpoints.archive_references():
                    self.assertEqual(queued[ref['path']],ref['sha256'])
                self.assertIn(spec['prefix_path'],queued)
                restored,_=backend.restore()
                self.assertTrue(torch.equal(restored['model']['weight'],value['model']['weight']))
            finally:
                backend.close()


if __name__=='__main__': unittest.main()
