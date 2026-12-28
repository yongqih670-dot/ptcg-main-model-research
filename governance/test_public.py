import copy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import public_sync as sync
import registry


class GovernanceTests(unittest.TestCase):
    def test_snapshots(self):
        report = sync.compare()
        self.assertEqual((report["overlap"], len(report["divergent"])), (148, 32))
        self.assertIn("public_agent.py", report["divergent"])

    def test_imports(self):
        for at, expected in [(".", "ptcg_lab"), ("src", "source/ptcg_lab")]:
            command = "import importlib.util as u; print(u.find_spec('ptcg_lab.public_agent').origin)"
            actual = subprocess.check_output([sys.executable, "-B", "-c", command],
                                             cwd=sync.ROOT / at, text=True)
            self.assertEqual(Path(actual.strip()), sync.ROOT / expected / "public_agent.py")

    def test_accounting(self):
        from ptcg_lab.ppo_accounting import update_decisions
        row = {"decisions": 8, "steps": [
            dict(epoch=0, offset=0, batch=5, skipped_for_kl=False),
            dict(epoch=0, offset=5, batch=3, skipped_for_kl=True)]}
        self.assertEqual(update_decisions(row), 5)
        row["steps"][1]["offset"] = 4
        with self.assertRaises(ValueError):
            update_decisions(row)

    def test_selective_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            local, dest = Path(tmp) / "local", Path(tmp) / "public"
            package = local / "ptcg_lab"
            package.mkdir(parents=True)
            dest.mkdir()
            name = "demo.py"
            data = b"x = 1\n"
            (package / name).write_bytes(data)
            with patch.object(sync, "SRC", dest), patch.object(sync, "allowed",
                    return_value={name: sync.digest(data)}):
                sync.compare(local)
                self.assertFalse(list(dest.iterdir()))
                with self.assertRaises(ValueError):
                    sync.copy_one(local, "../demo.py")
                sync.copy_one(local, name)
                with self.assertRaises(FileExistsError):
                    sync.copy_one(local, name)
                (package / name).write_bytes(b"x = 2\n")
                with self.assertRaises(ValueError):
                    sync.copy_one(local, name)
                self.assertEqual((dest / name).read_bytes(), data)

    def test_markers(self):
        for marker in (b"\0", b"/" + b"home/test", b"ghp_" + b"x" * 30,
                       b"pass" + b"word=" + b"example", b"x" * 140000):
            with self.assertRaises(ValueError):
                sync.scan(marker)

    def test_well_formed_but_wrong_fingerprint(self):
        rows = registry.load(registry.DIRECTORY / "registry.json")
        rows[11]["receipt_sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "initial closed records"):
            registry.check(rows)

    def test_new_closed_stages(self):
        rows = registry.load(registry.DIRECTORY / "registry.json")
        for row in rows[12:20]:
            self.assertEqual(registry.validate(row)["n"], row["n"])
        for key in ("V6-active", "OP1ABC", "V6-verify/other"):
            with self.assertRaisesRegex(ValueError, "identity"):
                registry.validate(dict(rows[12], id=key))
        rows[19]["n"] += 1000
        with self.assertRaisesRegex(ValueError, "December"):
            registry.check(rows)

    def test_followup_boundaries(self):
        rows = registry.load(registry.DIRECTORY / "registry.json")
        records = {r["id"]: r for r in rows}
        data = {k: registry.validate(r) for k, r in records.items()}
        for stage, section, field, value, label in [
            ("FT1", "guard", "delta_pp", -4, "BO3 score"),
            ("GT1", "diagnostic", "WDL", {"A": [49, 0, 192]}, "BO3 total"),
            ("GT3", "vs_V6", "reply_two_units", 900, "pressure thresholds"),
        ]:
            with self.subTest(stage=stage), patch.dict(data[stage][section], {field: value}):
                with self.assertRaisesRegex(ValueError, label):
                    registry.check_followups(records, data)
        rows[24]["receipt_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "follow-ups"):
            registry.check(rows)

    def test_registry_rejects_drift(self):
        rows = registry.load(registry.DIRECTORY / "registry.json")
        for key, value in (("status", "active"), ("n", -1), ("evidence_sha256", "0"*64),
                           ("models", {"D1": "bad"}), ("evidence", "../secret")):
            row = copy.deepcopy(rows[1])
            row[key] = value
            with self.assertRaises(ValueError):
                registry.validate(row)
        with self.assertRaises(ValueError):
            registry.check(rows + rows[:1])


def load_tests(loader, tests, pattern):
    sys.path.insert(0, str(sync.ROOT / "src"))
    for name in ("test_automatic_usage", "test_local_gpu_guard", "test_machine_lanes",
                 "test_opponent_league", "test_sprint_protocol", "test_baseline"):
        tests.addTests(loader.loadTestsFromName(name))
    return tests


if __name__ == "__main__":
    unittest.main(verbosity=2)
