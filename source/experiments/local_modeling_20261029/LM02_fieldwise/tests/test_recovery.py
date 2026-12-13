from pathlib import Path
import sys,tempfile,gzip,json,copy
import unittest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'source'))
import torch
from lm.control import sha,atomic
from lm.recovery import recover_tail


class RecoveryTests(unittest.TestCase):
    def test_complete_postcheckpoint_tail_replayed_once_and_unfinished_id_excluded(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as temporary:
            run=Path(temporary);path=run/'series-000007.pt.gz'
            summary={'series_id':7,'policy_version':'4','statuses':['DONE','DONE']}
            data={'decisions':[{'series_id':7,'policy_version':'4','marker':'complete_public_trajectory'}],
                'summary':summary,'rng_after':{'new':9},'sampler_rng_after':torch.tensor([8,9],dtype=torch.uint8)}
            with gzip.open(path,'wb') as stream:torch.save(data,stream)
            atomic(run/'series-000007.json',dict(summary,trajectory_path=str(path.relative_to(ROOT)),trajectory_sha256=sha(path)))
            atomic(run/'inflight.json',{'series_id':8})
            saved={'pending':[{'marker':'old'}],'completed':[],'excluded':[],'next_series_id':7,'version':4,
                'rng':{'old':1},'sampler_rng':torch.tensor([1,2],dtype=torch.uint8)}
            restored=recover_tail(run,saved)
            self.assertEqual(len(restored['pending']),2);self.assertEqual(restored['next_series_id'],9)
            self.assertEqual(restored['replayed'],[7]);self.assertEqual(restored['excluded'][0]['series_id'],8)
            self.assertEqual(restored['rng'],{'new':9})
            saved2=dict(saved,**{k:restored[k] for k in ('pending','completed','excluded','next_series_id','rng','sampler_rng')})
            again=recover_tail(run,saved2);self.assertEqual(len(again['pending']),2);self.assertEqual(again['replayed'],[])
            self.assertEqual(again['excluded'],restored['excluded'])
            with path.open('ab') as stream:stream.write(b'corruption')
            with self.assertRaises(ValueError):recover_tail(run,saved)


if __name__=='__main__':unittest.main()
