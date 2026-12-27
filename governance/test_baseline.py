"""Public port checks. Run via governance/check.py or governance/test_public.py."""
from importlib import import_module
from pathlib import Path
import unittest

from local_inventory import NEW, DIVERGENT
from public_sync import ROOT, archive, digest
from ptcg_lab.ptcg_sprint_headroom import inspect_baseline


class PublicModules(unittest.TestCase):
    def test_inventory(self):
        frozen = {digest(k[7:].encode()) for k in archive() if k.startswith("source/")}
        self.assertEqual((len(NEW), len(DIVERGENT)), (147, 254))
        self.assertEqual(len({p for p, _, _ in NEW + DIVERGENT}), 401)
        for p, sha, port in NEW + DIVERGENT:
            self.assertEqual(p in frozen, (p, sha, port) in DIVERGENT)
            self.assertRegex(sha, "^[a-f0-9]{64}$")
            if port.startswith("src/"):
                module = import_module("ptcg_lab." + Path(port).stem)
                self.assertEqual(Path(module.__file__), ROOT / port)
            elif port.startswith("governance/"):
                self.assertTrue((ROOT / port).is_file())

    def test_fallbacks(self):
        for name in ("evaluate", "dm4_io", "agents", "io", "replay_data"):
            module = import_module("ptcg_lab." + name)
            self.assertEqual(Path(module.__file__), ROOT / "source/ptcg_lab" / (name + ".py"))

    def test_headroom(self):
        targets = list("abcd")
        rows = [dict(task=dict(arm="base", id=i, seat=i % 2, opponent=op), outcome="win")
                for i, op in enumerate("aabbccdd")]
        self.assertTrue(inspect_baseline(rows, "base", targets)["warning"])
        rows[0]["outcome"] = "draw"
        result = inspect_baseline(rows, "base", targets)
        self.assertEqual(result["score"], 15/16)
        self.assertIsNone(result["warning"])
        for invalid in (rows[:-1], rows + rows[:1], rows + [dict(task=dict(arm="candidate"))]):
            with self.assertRaises(ValueError):
                inspect_baseline(invalid, "base", targets)
