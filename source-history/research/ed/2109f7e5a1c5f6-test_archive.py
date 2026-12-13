import base64,gzip,hashlib,json,pathlib,sys,time,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from archive_link import GzipSink,unpack
from archive_protocol import plan,complete,digest
from common import R,save,receipt,stamp
def packet(raw):
    packed=gzip.compress(raw,mtime=0)
    return {'codec':'gzip','data':base64.b64encode(packed).decode(),'raw_chunk_bytes':len(raw),'raw_chunk_sha256':hashlib.sha256(raw).hexdigest(),'gzip_chunk_sha256':hashlib.sha256(packed).hexdigest()}
class ArchiveTests(unittest.TestCase):
    def test_lossless_chunk_roundtrip(self):
        raw=bytes(range(256))*4096;self.assertEqual(unpack(packet(raw)),raw)
    def test_truncated_gzip_rejected(self):
        p=packet(b'raw');p['data']=base64.b64encode(base64.b64decode(p['data'])[:-4]).decode();p['gzip_chunk_sha256']=hashlib.sha256(base64.b64decode(p['data'])).hexdigest()
        with self.assertRaises(AssertionError):unpack(p)
    def test_trailing_gzip_data_rejected(self):
        p=packet(b'raw');encoded=base64.b64decode(p['data'])+b'extra';p['data']=base64.b64encode(encoded).decode();p['gzip_chunk_sha256']=hashlib.sha256(encoded).hexdigest()
        with self.assertRaises(AssertionError):unpack(p)
    def test_decoded_size_bomb_rejected(self):
        p=packet(b'x'*(2**20+100));p['raw_chunk_bytes']=10
        with self.assertRaises(AssertionError):unpack(p)
    def test_wrong_raw_hash_rejected(self):
        p=packet(b'raw');p['raw_chunk_sha256']='0'*64
        with self.assertRaises(AssertionError):unpack(p)
    def fixture(self):
        folder=R/'reports'/('sink-fixture-'+str(time.time_ns()));folder.mkdir();return GzipSink({},folder,set())
    def row(self,raw):return {'path':'raw.bin','bytes':len(raw),'identity':[1,2,len(raw),4,5,1005,33152],'sha256':hashlib.sha256(raw).hexdigest(),'full_server_hash_verified':True,'missing_original_exported':True}
    def test_real_durable_sink_original_hash(self):
        sink=self.fixture();raw=b'actual-original'*2000;row=self.row(raw);sink.header(row)
        sink.data({'sha256':row['sha256'],'offset':0,**packet(raw)});sink.finish({'sha256':row['sha256'],'bytes':len(raw)})
        self.assertEqual(pathlib.Path(sink.index[row['sha256']]['source']).read_bytes(),raw);self.assertIsNone(sink.current)
    def test_truncated_file_never_promoted(self):
        sink=self.fixture();row=self.row(b'abcdef');sink.header(row);sink.data({'sha256':row['sha256'],'offset':0,**packet(b'abc')})
        with self.assertRaises(ValueError):sink.finish({'sha256':row['sha256'],'bytes':6})
        sink.close_partial();self.assertFalse((sink.folder/(row['sha256']+'.bin')).exists())
    def test_offset_gap_fails(self):
        sink=self.fixture();row=self.row(b'ab');sink.header(row)
        with self.assertRaises(ValueError):sink.data({'sha256':row['sha256'],'offset':1,**packet(b'ab')})
        sink.close_partial()
    def test_changed_final_census_rejected(self):
        initial=[{'path':'file','bytes':1,'identity':[1,2,1,4,5,1005,33152]}];shards=plan(initial)
        with self.assertRaises(ValueError):complete(initial,[{**initial[0],'bytes':2,'identity':[1,2,2,4,5,1005,33152]}],shards,[])
    def test_large_case_split_and_no_file_omitted(self):
        rows=[{'path':str(i),'bytes':30*2**20,'identity':[1,i,30*2**20,4,5,1005,33152]} for i in range(4)]
        shards=plan(rows);self.assertEqual(len(shards),2);self.assertEqual(sum(len(s['rows']) for s in shards),4)
        self.assertTrue(all(s['work_bytes_upper']<=128*2**20 for s in shards))
    def strong_fixture(self):
        raw=b'raw';base={'path':'f','bytes':3,'identity':[1,2,3,4,5,1005,33152],'sha256':hashlib.sha256(raw).hexdigest(),'gzip_wire_bytes_upper':5000};groups=plan([base])
        result={'shard_id':0,'request_rows_sha256':groups[0]['sha256'],'rows':[{**base,'full_server_hash_verified':True,'missing_original_exported':False}],'read_bytes':3,'all_exact_local_bytes_verified':True}
        return [base],groups,result
    def test_stronger_census_all_fields_preserved_in_completion(self):
        initial,groups,result=self.strong_fixture();value=complete(initial,initial,groups,[result]);self.assertTrue(value['census_exact'])
    def test_changed_stronger_census_hash_cannot_be_dropped(self):
        initial,groups,result=self.strong_fixture();result['rows'][0]['sha256']='0'*64
        with self.assertRaises(ValueError):complete(initial,initial,groups,[result])
if __name__=='__main__':
    start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ArchiveTests))
    save(R/'reports'/('ARCHIVE_TESTS-'+stamp()+'.json'),{'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors)})
    receipt('CPU','archive-tests',start,method='Actual consolidated lossless chunk, bounds, durable original sink, truncation, census and fixed-shard tests; no server/GPU work')
    sys.exit(not result.wasSuccessful())
