from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
V2=Path(__file__).resolve().parents[1];sys.path.insert(0,str(V2/'source'))
from fo_v2.durable import Capacity
from fo_v2.transactional import TransactionalObjects

class TransactionReserveTests(unittest.TestCase):
    def test_publication_reserves_both_pathnames(self):
        with tempfile.TemporaryDirectory() as d:
            c=Capacity(d,1800,free_reserve=0,metadata_reserve=0,scan=lambda:0,disk_free=lambda:100000)
            o=TransactionalObjects(d,c,rate=None)
            try:
                with self.assertRaises(OSError):o.put(lambda s:s.write(b'x'*1000),1000)
                self.assertFalse(list((Path(d)/'objects').glob('*.bin')))
            finally:o.close()
    def test_failed_unlink_counts_both_retained_names(self):
        with tempfile.TemporaryDirectory() as d:
            c=Capacity(d,2**30,free_reserve=0);o=TransactionalObjects(d,c,rate=None);original=Path.unlink
            def denied(p,*args,**kw):
                if p.suffix=='.partial':raise PermissionError('injected unlink denied')
                return original(p,*args,**kw)
            try:
                with patch.object(Path,'unlink',denied):
                    with self.assertRaises(PermissionError):o.put(lambda s:s.write(b'x'*1234),2000)
                self.assertEqual(len(list((Path(d)/'objects').glob('*'))),2)
                self.assertGreaterEqual(c.used,2468);self.assertEqual(c.reservations,{})
            finally:o.close()
