import json,tempfile,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'source'))
from lm.control import sha
from lm.retention import retire


class RetentionTests(unittest.TestCase):
    def test_list_catalog_and_pinned_dict_preserve_exact_two_recovery_points(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as tmp:
            root=Path(tmp);run=root/'runs/example';run.mkdir(parents=True)
            for directory in ('configs','control'):(root/directory).mkdir()
            (root/'configs/opponents.json').write_text('[{"id":"fixed"}]')
            points=[]
            for index in range(4):
                p=run/f'checkpoint-{index:04d}.pt';p.write_bytes(bytes([index])*128)
                points.append({'path':str(p),'sha256':sha(p),'bytes':128})
            (root/'configs/resume.json').write_text(json.dumps({'resume_checkpoint':points[0]}))
            with patch('lm.retention.ROOT',root):
                removed=retire(run,points)
            self.assertEqual([r['sha256'] for r in removed],[points[1]['sha256']])
            for i in (0,2,3):self.assertTrue(Path(points[i]['path']).exists())
            self.assertEqual(sha(Path(points[3]['path'])),points[3]['sha256'])


if __name__=='__main__':unittest.main()
