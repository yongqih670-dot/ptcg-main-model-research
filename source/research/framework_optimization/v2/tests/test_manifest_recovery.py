from pathlib import Path
import random,shutil,sys,tempfile,unittest,numpy as np,torch
V2=Path(__file__).resolve().parents[1];sys.path.insert(0,str(V2/'source'))
from fo_v2.durable import Capacity,Objects
from fo_v2.checkpoint import Checkpoints

class ManifestRecoveryTests(unittest.TestCase):
    def test_archive_descriptors_rebuild_two_full_points_in_fresh_namespace(self):
        with tempfile.TemporaryDirectory() as source,tempfile.TemporaryDirectory() as target:
            c=Capacity(source,2**30,free_reserve=0);o=Objects(source,c,rate=None);p=Checkpoints(o,'run',1)
            try:
                p.publish_model(1,{'model':{'actor':torch.ones(2),'critic':torch.ones(1)},'optimizer':{'state':1}},maximum=2**20)
                tail={'rng':{'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]},'league':[],'pending':[], 'version':1,'trained_decisions':10,'next_series_id':1}
                for sid in (1,2):
                    tail['next_series_id']=sid;p.commit(tail,{k:tail[k] for k in ('version','trained_decisions','next_series_id')},maximum=2**20)
                refs=p.archive_references();descriptors=[x['manifest'] for x in p.points]
                self.assertTrue(all(r in refs for r in descriptors))
                for ref in refs:
                    dest=Path(target)/ref['path'];dest.parent.mkdir(exist_ok=True);shutil.copyfile(Path(source)/ref['path'],dest)
            finally:o.close()
            c=Capacity(target,2**30,free_reserve=0);o=Objects(target,c,rate=None)
            try:
                rebuilt=Checkpoints(o,'run',1);rebuilt.rebuild_from_manifests(descriptors);value,_=rebuilt.restore()
                self.assertEqual(value['next_series_id'],2);self.assertEqual(len(rebuilt.points),2)
                with self.assertRaises(ValueError):rebuilt.rebuild_from_manifests(descriptors)
            finally:o.close()
