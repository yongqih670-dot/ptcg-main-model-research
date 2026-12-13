from pathlib import Path
import sys,tempfile,unittest,torch,random,numpy as np
V2=Path(__file__).resolve().parents[1];sys.path.insert(0,str(V2/'source'))
from fo_v2.durable import Capacity,Objects,full_hash
from fo_v2.bridge import DriverCheckpoints

class BridgeTests(unittest.TestCase):
    def test_canonical_complete_pending_restored_without_reserializing_model(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c=Capacity(root,2**30,free_reserve=0);o=Objects(root,c,rate=None)
            try:
                source=root/'complete-input';source.write_bytes(b'whole complete BO3')
                b=DriverCheckpoints(o,'run',1);digest,size=full_hash(source)
                b.stage('rollouts/v0001-s000000.pt',source,digest,size)
                value=dict(model={'actor':torch.ones(3),'critic':torch.ones(2)},optimizer={'moment':torch.ones(3)},rng={'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]},league=['frozen'],pending=[0],version=1,trained_decisions=10,next_series_id=1)
                b.save(value,['rollouts/v0001-s000000.pt']);b.save(value,['rollouts/v0001-s000000.pt'])
                restored,_=b.restore();self.assertEqual(restored['pending'],[0]);self.assertEqual((root/'rollouts/v0001-s000000.pt').read_bytes(),source.read_bytes())
                self.assertTrue(torch.equal(restored['model']['critic'],value['model']['critic']))
                self.assertEqual(len(b.checkpoints.points),2)
                with self.assertRaises(ValueError):b.save(value,['missing-reference'])
            finally:o.close()
