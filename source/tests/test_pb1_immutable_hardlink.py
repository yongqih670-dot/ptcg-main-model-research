"""Real filesystem same-byte preservation, rejection and complete rollback."""
from pathlib import Path
import hashlib,os,tempfile,unittest
from scripts.pb1_immutable_hardlink import merge_group

class ImmutableHardlinks(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.closed=self.root/'closed';self.closed.mkdir()
        self.a=self.closed/'a.bin';self.b=self.closed/'b.bin';self.data=b'original frozen state\0'*1000
        self.a.write_bytes(self.data);self.b.write_bytes(self.data);self.uid=self.a.stat().st_uid
    def row(self,p):
        st=p.stat();return {'device':st.st_dev,'inode':st.st_ino,'nlink':st.st_nlink,'bytes':st.st_size,
            'uid':st.st_uid,'gid':st.st_gid,'mode':st.st_mode&0o7777,'mtime_ns':st.st_mtime_ns,
            'physical_allocated_bytes':getattr(st,'st_blocks',st.st_size//512+1)*512,'aliases':[str(p)]}
    def apply(self,group=None,**kw):
        group=group or {'sha256':hashlib.sha256(self.data).hexdigest(),'bytes':len(self.data),'inodes':[self.row(self.a),self.row(self.b)]}
        return merge_group(self.root,group,self.root/'support/transaction',[self.closed],self.uid,lambda n:None,lambda:None,lambda event,value:None,**kw)
    def test_every_original_path_full_byte_sequence_and_mode_remains(self):
        result=self.apply();self.assertEqual(result['status'],'consolidated')
        self.assertEqual(self.a.read_bytes(),self.data);self.assertEqual(self.b.read_bytes(),self.data)
        self.assertEqual(self.a.stat().st_ino,self.b.stat().st_ino)
        self.assertEqual(self.a.stat().st_mode,self.b.stat().st_mode)
    def test_unknown_link_is_rejected_before_mutation(self):
        group={'sha256':hashlib.sha256(self.data).hexdigest(),'bytes':len(self.data),'inodes':[self.row(self.a),self.row(self.b)]}
        outside=self.root/'unregistered.bin';os.link(self.b,outside)
        with self.assertRaises(ValueError):self.apply(group)
        self.assertNotEqual(self.a.stat().st_ino,self.b.stat().st_ino)
    def test_an_intentionally_bad_old_fixture_remains_unmodified(self):
        self.b.write_bytes(self.data[:-1]+b'!');before=self.b.read_bytes()
        result=self.apply();self.assertEqual(result['status'],'no_verified_duplicate_pair')
        self.assertEqual(self.b.read_bytes(),before);self.assertNotEqual(self.a.stat().st_ino,self.b.stat().st_ino)
    def test_failure_after_replacement_restores_both_original_inodes(self):
        ino=(self.a.stat().st_ino,self.b.stat().st_ino)
        def fail():raise RuntimeError('Injected post-replacement failure')
        with self.assertRaises(RuntimeError):self.apply(after_replace=fail)
        self.assertEqual((self.a.stat().st_ino,self.b.stat().st_ino),ino)
        self.assertEqual(self.a.read_bytes(),self.data);self.assertEqual(self.b.read_bytes(),self.data)
        self.assertEqual(list((self.root/'support/transaction').iterdir()),[])
if __name__=='__main__':unittest.main()
