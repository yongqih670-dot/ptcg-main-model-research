import importlib.util
from pathlib import Path
import tempfile
import unittest
import hashlib,json
from types import SimpleNamespace
from unittest.mock import patch

from ptcg_lab import sprint_protocol as sp
from ptcg_lab.sprint_schedule import candidate_schedule


class Sprint(unittest.TestCase):
    def setUp(self):
        self.plan=candidate_schedule()
        self.args=(["A","B"],list("abcd"),list("efghij"))

    def records(self,phase):
        return [dict(task=t,outcome="win" if t["arm"]=="B" else "loss")
                for t in sp.tasks(self.plan,phase,*self.args)]

    def test_confirmation(self):
        first=self.records("screen")
        last=self.records("confirm")
        check=sp.compare(self.plan,"screen",*self.args,first)
        self.assertEqual(check["per_arm"],500)
        self.assertEqual(check["decision"],"advance")
        with self.assertRaises(ValueError): sp.compare(self.plan,"confirm",*self.args,last)
        with self.assertRaises(ValueError): sp.compare(self.plan,"confirm",*self.args,first+last,screen=check)
        result=sp.compare(self.plan,"confirm",*self.args,last,screen=check)
        self.assertEqual(result["per_arm"],2400)
        self.assertEqual(result["target"]["delta"],1)
        self.assertEqual(result["decision"],"eligible_for_review")

    def test_failures(self):
        self.plan["confirm"]["cells"][0].update(first=0,stop=300)
        with self.assertRaises(ValueError):self.records("screen")
        self.plan=candidate_schedule()
        rows=self.records("screen")
        for row in rows:
            row["outcome"]="loss" if row["task"]["arm"]=="B" else "win"
        self.assertEqual(sp.compare(self.plan,"screen",*self.args,rows)["decision"],"stop")
        with self.assertRaises(ValueError):sp.compare(self.plan,"screen",*self.args,rows[:-1])
        with self.assertRaises(ValueError):sp.compare(self.plan,"screen",*self.args,rows+rows[:1])

    def test_replay_selection(self):
        for seat in (0,1):
            rows=[r["task"]for r in self.records("screen")if r["task"]["arm"]=="B"and r["task"]["seat"]==seat]
            self.assertEqual(sum(sp.keep_replay(t,"win")for t in rows),25)
            self.assertTrue(all(sp.keep_replay(t,"loss") and sp.keep_replay(t,"draw")for t in rows))
        self.assertTrue(all(sp.keep_replay(t["task"],"win")for t in self.records("confirm")))

    @unittest.skipUnless(importlib.util.find_spec("torch"), "optional torch")
    def test_snapshot_pair(self):
        import torch
        torch.set_num_threads(1)
        def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
        def make(root,b):
            x=root/b
            meta={};entries=[]
            for v in range(7):
                f=x/f"v{v:05d}"/"model.pt";f.parent.mkdir(parents=True)
                torch.save({"x":torch.tensor(v*1.,dtype=torch.float32),"ids":torch.tensor([37])},f)
                rel=f.relative_to(x).as_posix()
                meta[rel]=dict(sha256=sha(f),bytes=f.stat().st_size)
                entries.append(dict(path=rel,**meta[rel]))
            result=dict(complete=True,engineering_only=False,scientific_credit=60,updates=6,branch=b,
                        model_health=[dict(version=i+1,new_effective_unique=10)for i in range(6)],pending_objects=[],history_models=entries)
            info=x/"DM4_PPO_RESULT.json"
            info.write_text(json.dumps(result))
            meta[info.name]=dict(sha256=sha(info))
            (x/"DM_BRANCH_ARCHIVE.json").write_text(json.dumps(dict(entries=meta,complete=True,file_and_full_SHA256_verified=True)))
            return x
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            dirs={b:make(root,b) for b in "AB"}
            out=root/"swa"
            proof=sp.publish_pair(dirs,out)
            for b in "AB":
                self.assertEqual(proof[b]["versions"],[2,3,4,5,6])
                data=torch.load(out/(b+"_swa5.pt"),weights_only=True)
                self.assertEqual(data["x"].item(),4.)
                self.assertEqual(data["ids"].item(),37)
            (dirs["B"]/"v00004"/"model.pt").write_bytes(b"bad data")
            with self.assertRaises(ValueError):sp.publish_pair(dirs,root/"rejected")
            self.assertFalse((root/"rejected").exists())
            with self.assertRaises(ValueError):sp.mean_five([dict(b=torch.tensor(i)) for i in range(5)])
