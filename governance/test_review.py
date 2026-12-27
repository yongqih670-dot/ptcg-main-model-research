"""Regression tests for review decisions and private, read-only previews."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import preview
import review
from public_sync import digest, scan


class ReviewTests(unittest.TestCase):
    def test_hand_edits(self):
        data = b"def answer(): return 42\n"
        for path in ("src/ptcg_lab/manual.py", "governance/test_manual.py",
                     "experiments/registry.json", "experiments/README.md"):
            approvals = {path: [digest(data)]}
            review.inspect_blob(path, data, approvals)
            with self.assertRaisesRegex(ValueError, "Unreviewed"):
                review.inspect_blob(path, data + b" ", approvals)

    def test_artifacts_and_partial_batches(self):
        groups = {"core": {"a": ["a" * 64]}, "modules": {"b": [], "c": []}}
        self.assertEqual(set(review.active(groups, {"a"})), {"a"})
        for extra in ("b", "training.pt", "archive.zip", "replay.jsonl", "secrets.env"):
            with self.assertRaises(ValueError):
                review.active(groups, {"a", extra})

    def test_duplicate_and_invalid_reviews(self):
        for data in (b'{"core":{}, "core":{}}', b"[]",
                     json.dumps({name: {"module": ["bad"]} for name in review.BATCHES}).encode()):
            with self.assertRaises(ValueError):
                review.approvals(data)

    def test_markers_even_when_hash_matches(self):
        for data in (b"bear" + b"er " + b"x" * 30, b"ssh-" + b"ed25519 " + b"A" * 22,
                     b"client_sec" + b"ret = 'example'", b"file:" + b"//example",
                     b"\x01", b"\xff", chr(0x202e).encode()):
            with self.assertRaises(ValueError):
                review.inspect_blob("demo", data, {"demo": [digest(data)]})

    def test_three_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            tree = Path(temp)
            for part in preview.AREAS:
                (tree / part).mkdir()
                (tree / part / "x.py").write_bytes(b"pass\r\n")
            frozen = {"source/ptcg_lab/x.py": digest(b"pass\n"),
                      "source/scripts/x.py": digest(b"pass\r\n"),
                      "source/tests/old.py": digest(b"pass\n")}
            before = sorted(tree.rglob("*"))
            with patch.object(preview, "archive", return_value=frozen):
                report = preview.compare(tree)
            self.assertEqual(report["counts"], dict(new=1, different=1, same=1, missing=1))
            self.assertEqual(sorted(tree.rglob("*")), before)
            self.assertEqual((tree / "ptcg_lab/x.py").read_bytes(), b"pass\r\n")

    def test_history_checks_discarded_content(self):
        rev = "a" * 40
        path = "governance/test_public.py"
        approved = {path: [digest(b"pass\n")]}
        raw = b":100644 100644 old new M\0" + path.encode() + b"\0"
        replies = [(rev + "\n").encode(), b"parent\n", raw, b"pass\n# unexpected\n"]
        with patch.object(review, "check_index", return_value=approved), \
                patch.object(review, "git", side_effect=replies):
            with self.assertRaisesRegex(ValueError, "Unreviewed content"):
                review.check_history("b" * 40, rev)


if __name__ == "__main__":
    unittest.main(verbosity=2)
