import gzip,hashlib,json,pathlib,sys,threading,time,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from bounded_diagnostics import Audit
from admission import admit
C=pathlib.Path(__file__).resolve().parent;R=C.parent
class StorageTests(unittest.TestCase):
    def path(self,label):return C/'reports'/(label+'-'+str(time.time_ns())+'.jsonl.gz')
    def test_1200_record_actual_XML_storage_replay_lossless_and_bounded(self):
        source=C/'STORAGE_FIXTURE.jsonl'
        with source.open(encoding='utf-8') as stream:raw=[json.loads(s) for s in stream if json.loads(s)['event']=='query']
        query=max(raw,key=lambda r:len(json.dumps(r,separators=(',',':'),ensure_ascii=True).encode()))
        line=(json.dumps(query,separators=(',',':'),ensure_ascii=True)+'\n').encode();out=self.path('1200-frame-storage-replay');audit=Audit(out)
        expected=hashlib.sha256()
        for i in range(1200):
            audit.emit(query);expected.update(line)
            if i%8==7:audit.q.join() # Explicit CPU replay flow control, not a real monitoring timing claim.
        audit.close();actual=hashlib.sha256();decoded=0
        with gzip.open(out,'rb') as stream:
            while True:
                block=stream.read(2**20)
                if not block:break
                actual.update(block);decoded+=len(block)
        self.assertEqual(expected.hexdigest(),actual.hexdigest());self.assertEqual(decoded,audit.bytes)
        self.assertEqual(audit.query_count,1200);self.assertTrue(audit.all_query_children_reaped)
        self.assertLessEqual(audit.retained_bytes,2*2**20);self.assertLessEqual(audit.queue_high_watermark,16)
        self.assertLessEqual(out.stat().st_size,32*2**20);self.assertLessEqual(audit.bytes,128*2**20)
        report={'status':'PASS_CPU_STORAGE_REPLAY_ONLY','replayed_actual_query_records':1200,'synthetic_timestamps_or_GPU_scientific_credit':False,
          'decoded_bytes':decoded,'physical_gzip_bytes':out.stat().st_size,'retained_RAM_bytes':audit.retained_bytes,
          'queue_high_watermark':audit.queue_high_watermark,'roundtrip_raw_bytes_sha256':actual.hexdigest(),
          'admission_at900_seconds':admit(len(line)+3000,900),'real_GPU_validation':False}
        (C/'reports/STORAGE_REPLAY_RESULT.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    def test_decoded_quota_fails_without_truncation(self):
        audit=Audit(max_bytes=20)
        with self.assertRaises(RuntimeError):audit.emit({'stdout':'x'*100})
        self.assertEqual(audit.bytes,0)
    def test_physical_quota_reserves_before_write(self):
        audit=Audit(self.path('physical-stop'),physical_limit=1024)
        audit.emit({'stdout':'x'*2048})
        with self.assertRaises(RuntimeError):audit.close()
        self.assertLess(audit.physical_bytes,1024)
    def test_queue_fills_without_blocking_and_reports_error(self):
        release=threading.Event();audit=Audit(self.path('queue-full'),write_hook=lambda:release.wait(3));error=None;start=time.monotonic()
        try:
            for _ in range(30):audit.emit({'event':'test','stdout':'bounded'})
        except RuntimeError as e:error=str(e)
        self.assertIsNotNone(error);self.assertIn('queue full',error);self.assertLess(time.monotonic()-start,.5)
        release.set();audit.close()
    def test_cumulative_query_counters_survive_ring_eviction(self):
        audit=Audit(retained_limit=1000)
        for _ in range(500):audit.emit({'event':'query','reaped':True,'readers_joined':True,'stdout':'x'*500})
        audit.emit({'event':'query','reaped':False,'readers_joined':False,'stdout':'x'*500})
        for _ in range(5):audit.emit({'event':'other','stdout':'x'*500})
        self.assertEqual(audit.query_count,501);self.assertFalse(audit.all_query_children_reaped);self.assertLess(len(audit.records),3)
    def test_partial_stdout_stderr_are_losslessly_retained(self):
        out=self.path('partial-output');audit=Audit(out);record={'event':'query','reaped':True,'readers_joined':True,'stdout':'<nvidia_smi_log>','stderr':'timeout; 部分输出','parser_result':'NOT_RUN'}
        audit.emit(record);audit.close();self.assertEqual(json.loads(gzip.decompress(out.read_bytes())),record)
    def test_pre_admission_rejects_oversized_measured_volume(self):
        with self.assertRaises(ValueError):admit(256*2**10,1200)
        with self.assertRaises(ValueError):admit(75000,900,growth_reserve_bytes=64*2**20)
if __name__=='__main__':
    start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(StorageTests))
    report={'kind':'CPU','status':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'seconds':time.monotonic()-start,'GPU_work':False}
    (C/'reports'/('CPU-storage-tests-'+str(time.time_ns())+'.json')).write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report));sys.exit(not result.wasSuccessful())
