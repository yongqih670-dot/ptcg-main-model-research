import copy
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import time
import unittest
import numpy as np
import torch

V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(V2/'source'))
from fo_v2.durable import Capacity,Objects,atomic_json,read,full_hash,exclusive
from fo_v2.checkpoint import Checkpoints,split_legacy
from fo_v2.control import Lifecycle,outcome,future_policy,gpu_pressure
from fo_v2.archive import AsyncArchive,watermarks
from fo_v2.bundle import LocalBundleTransport,validate
from fo_v2.cadence import Cadence
from fo_v2.io_budget import ReadEnvelope

torch.set_num_threads(2)


def assert_equal(test,a,b):
    if isinstance(a,torch.Tensor):test.assertTrue(torch.equal(a,b));return
    if isinstance(a,np.ndarray):test.assertTrue(np.array_equal(a,b));return
    if isinstance(a,dict):
        test.assertEqual(set(a),set(b))
        for k in a:assert_equal(test,a[k],b[k])
    elif isinstance(a,(list,tuple)):
        test.assertEqual(len(a),len(b))
        for x,y in zip(a,b):assert_equal(test,x,y)
    else:test.assertEqual(a,b)


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.cap=Capacity(self.root,2**30,free_reserve=0)
        self.o=Objects(self.root,self.cap,rate=None);self.cp=Checkpoints(self.o,'fixture-run',1)
    def tearDown(self):self.o.close();self.tmp.cleanup()
    def state(self,version=3,next_series=8):
        x=torch.arange(64,dtype=torch.float32)
        return dict(model={'actor':x[:32],'critic':x[32:]},optimizer={'moment':x.clone(),'step':torch.tensor(1)},
                    rng=dict(python=random.getstate(),numpy=np.random.get_state(),torch=torch.get_rng_state(),cuda=[]),
                    cpu_sampler_rng=copy.deepcopy(random.getstate()),league=[{'version':version,'hash':'fixed'}],
                    pending=[{'series_id':6,'policy_version':version,'decisions':[1,2]}],
                    version=version,trained_decisions=42,next_series_id=next_series,updates=[dict(unique=42)])
    def commit(self,value=None):
        value=self.state() if value is None else value;m,t=split_legacy(value)
        if not self.cp.model or self.cp.model['version']!=value['version']:self.cp.publish_model(value['version'],m,maximum=2**20)
        return self.cp.commit(t,{k:value[k] for k in ('version','trained_decisions','next_series_id')},maximum=2**20)
    def test_full_state_two_points_and_aliases(self):
        value=self.state();self.commit(value);self.commit(value);restored,_=self.cp.restore();assert_equal(self,value,restored)
        self.assertEqual(restored['model']['actor'].untyped_storage().data_ptr(),restored['model']['critic'].untyped_storage().data_ptr())
        self.assertEqual(len(read(self.cp.path)['points']),2)
    def test_same_model_not_reserialized(self):
        self.commit();m=self.cp.model;count=self.o.stats['objects'];self.commit(self.state(next_series=9))
        self.assertEqual(m,self.cp.model);self.assertEqual(self.o.stats['objects'],count+2)  # tail plus immutable descriptor
        with self.assertRaises(ValueError):self.cp.publish_model(3,split_legacy(self.state())[0])
    def test_complete_reference_pin_and_ACK_deletion(self):
        ref=self.o.put(lambda s:s.write(b'pending BO3'),100)
        v=self.state();m,t=split_legacy(v);self.cp.publish_model(3,m,maximum=2**20)
        cursor={k:v[k] for k in ('version','trained_decisions','next_series_id')}
        self.cp.commit(t,cursor,[ref],maximum=2**20)
        validator=lambda ack,r:self.assertEqual(ack['sha256'],r['sha256'])
        self.assertFalse(self.cp.delete_acknowledged(ref,validator,ref,active_hashes=()))
        self.commit();self.commit();self.assertFalse(self.cp.delete_acknowledged(ref,validator,ref,active_hashes=[ref['sha256']]))
        self.assertTrue(self.cp.delete_acknowledged(ref,validator,ref,active_hashes=()))
    def test_reference_mutation_invalidates_cached_hash(self):
        ref=self.o.put(lambda s:s.write(b'abc'),100);p=self.root/ref['path'];old=p.stat();p.write_bytes(b'xyz');os.utime(p,ns=(old.st_atime_ns,old.st_mtime_ns))
        with self.assertRaises(ValueError):self.o.evidence.verify(ref)
    def test_restore_rehashes_even_with_warm_cache(self):
        self.commit();before=self.o.evidence.bytes_read;self.cp.restore();self.assertGreater(self.o.evidence.bytes_read,before)
    def test_streaming_writer_and_independent_verifier_match(self):
        data=b'abc'*(2**20);ref=self.o.put(lambda s:s.write(data),4*2**20)
        self.assertEqual(ref['sha256'],hashlib.sha256(data).hexdigest());self.assertEqual(self.o.stats['fsyncs'],1)
        self.assertEqual(self.o.evidence.bytes_read,len(data))
    def test_half_write_is_not_a_recovery_point(self):
        self.commit();prior=self.cp.path.read_bytes()
        def bad(s):s.write(b'x'*2**20);raise ConnectionError('injected')
        with self.assertRaises(ConnectionError):self.o.put(bad,2*2**20)
        self.assertEqual(self.cp.path.read_bytes(),prior);self.assertTrue(list((self.root/'objects').glob('*.partial')))
        self.assertGreaterEqual(self.cap.used,2**20)
    def test_before_index_crash_keeps_old_commit(self):
        self.commit();old=self.cp.path.read_bytes();self.cp.fault=lambda stage:(_ for _ in ()).throw(RuntimeError(stage)) if stage=='before_index' else None
        with self.assertRaises(RuntimeError):self.commit(self.state(next_series=9))
        self.assertEqual(self.cp.path.read_bytes(),old);self.cp.restore()
    def test_after_index_crash_restores_new_commit(self):
        self.commit();self.cp.fault=lambda stage:(_ for _ in ()).throw(RuntimeError(stage)) if stage=='after_index' else None
        with self.assertRaises(RuntimeError):self.commit(self.state(next_series=9))
        restored,_=Checkpoints(self.o,'fixture-run',1).restore();self.assertEqual(restored['next_series_id'],9)
    def test_published_crash_is_charged_to_space(self):
        old=self.cap.used;self.o.fault=lambda stage:(_ for _ in ()).throw(RuntimeError(stage)) if stage=='object_published' else None
        with self.assertRaises(RuntimeError):self.o.put(lambda s:s.write(b'x'*1234),2048)
        self.assertEqual(self.cap.used-old,1234)
    def test_single_writer_fence(self):
        with self.assertRaises(OSError):Objects(self.root,self.cap,rate=None)
    def test_no_symlink_or_escape(self):
        with self.assertRaises(ValueError):self.o.evidence.verify(dict(path='../foreign',sha256='x',bytes=0))
    def test_count_without_model_version_rejected(self):
        self.commit();v=self.state();v['trained_decisions']+=1
        with self.assertRaises(ValueError):self.commit(v)
    def test_fresh_process_index_owner_and_epoch(self):
        self.commit()
        with self.assertRaises(ValueError):Checkpoints(self.o,'other',1)
        with self.assertRaises(ValueError):Checkpoints(self.o,'fixture-run',2)
    def test_corrupt_index_fails_closed(self):
        self.commit();x=read(self.cp.path);x['points'][0]['cursor']['trained_decisions']=99;atomic_json(self.cp.path,x)
        with self.assertRaises(ValueError):self.cp.restore()
    def test_stop_before_object_publication_keeps_recovery(self):
        self.commit();old=self.cp.path.read_bytes();self.o.stop=lambda:(_ for _ in ()).throw(InterruptedError('user stop'))
        with self.assertRaises(InterruptedError):self.commit()
        self.assertEqual(old,self.cp.path.read_bytes())
    def test_model_update_seals_new_object(self):
        self.commit();old=self.cp.model;v=self.state(version=4);v['model']['actor']+=1;self.commit(v)
        self.assertNotEqual(old,self.cp.model);a,_=self.cp.restore(-2);self.assertEqual(a['version'],3)


class CapacityTests(unittest.TestCase):
    def test_shared_reader_reserves_one_aggregate_budget(self):
        from concurrent.futures import ThreadPoolExecutor
        r=ReadEnvelope(1024*1024);began=time.monotonic()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(r.consume,[8192]*8))
        self.assertEqual(r.total,65536);self.assertGreaterEqual(time.monotonic()-began,.06)
    def test_reservations_are_not_rate_based(self):
        with tempfile.TemporaryDirectory() as d:
            c=Capacity(d,1000,free_reserve=0,metadata_reserve=0,scan=lambda:100,disk_free=lambda:10000)
            token=c.reserve(800)
            with self.assertRaises(OSError):c.reserve(101)
            c.finish(token,200);self.assertEqual(c.used,300)
    def test_physical_free_enforced(self):
        with tempfile.TemporaryDirectory() as d:
            c=Capacity(d,10000,free_reserve=500,metadata_reserve=0,scan=lambda:0,disk_free=lambda:600)
            with self.assertRaises(OSError):c.reserve(101)
    def test_restart_counts_partial_files(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'half.partial').write_bytes(b'x'*123)
            c=Capacity(d,10000,free_reserve=0,metadata_reserve=0);self.assertEqual(c.used,123)
    def test_unknown_external_growth_reconciles(self):
        with tempfile.TemporaryDirectory() as d:
            c=Capacity(d,100000,free_reserve=0,metadata_reserve=0,reconcile_seconds=0)
            (Path(d)/'outside-writer').write_bytes(b'x'*80000)
            with self.assertRaises(OSError):c.reserve(30000)


class ControlTests(unittest.TestCase):
    def test_pending_launch_binds_only_existing_original_service(self):
        intent=dict(pending_start=True,run_id='run',lease_epoch=1,unit_name='own-unit',manifest_sha256='fixed',token='nonce')
        self.c.event('launch','launch_intent',intent,0)
        service={k:v for k,v in intent.items() if k!='pending_start'};service.update(pid=123,created=4.5)
        self.c.event('bound','bind_identity',dict(intent=intent,service=service,identity_verified=True),1)
        self.assertEqual(self.c.state()['identity'],service)
        with self.assertRaises(ValueError):self.c.event('relaunch','launch_intent',intent,2)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'lifecycle.json';self.c=Lifecycle(self.path,'run')
        self.identity=dict(pid=123,created=4.5,token='exact-service',epoch=1)
    def tearDown(self):self.tmp.cleanup()
    def test_launch_crash_unknown_blocks_duplicate(self):
        self.c.event('launch','launch_intent',self.identity,0)
        with self.assertRaises(ValueError):Lifecycle(self.path,'run').event('launch2','launch_intent',self.identity,1)
    def test_stop_wins_against_resume(self):
        self.c.event('stop','stop',{},0)
        with self.assertRaises(ValueError):self.c.event('launch','launch_intent',self.identity,1)
    def test_stale_event_does_not_erase_user_stop(self):
        self.c.event('stop','stop',{},0)
        with self.assertRaises(ValueError):self.c.event('charge','charge',dict(attempt_identity='a'),0)
        self.assertTrue(self.c.state()['stop'])
    def test_PID_reuse_rejected(self):
        self.c.event('launch','launch_intent',self.identity,0)
        wrong={**self.identity,'created':5.5}
        with self.assertRaises(ValueError):self.c.event('end','terminal',dict(identity=wrong,identity_verified=True,outcome='goal_complete'),1)
    def test_accounting_before_after_commit_crash_exactly_once(self):
        p=dict(attempt_identity='run/1',gpu_seconds=4.2)
        def crash(stage):
            if stage=='after_journal':raise RuntimeError('crash')
        with self.assertRaises(RuntimeError):self.c.event('account','charge',p,0,fault=crash)
        self.c.event('account','charge',p,0);self.c.event('account2','charge',p,1)
        self.assertEqual(len(self.c.state()['charges']),1)
    def test_conflicting_duplicate_event_rejected(self):
        self.c.event('stop','stop',{},0)
        with self.assertRaises(ValueError):self.c.event('stop','stop',{'new':True},1)
    def test_failed_archive_does_not_skip_other_finalization(self):
        called=[]
        errors=self.c.finalize({'archive':lambda key:(_ for _ in ()).throw(ConnectionError()),'logs':lambda key:called.append(key),'account':lambda key:called.append(key)})
        self.assertEqual(set(errors),{'archive'});self.assertEqual(len(called),2)
        self.c.finalize({'logs':lambda key:called.append(key),'account':lambda key:called.append(key)})
        self.assertEqual(len(called),2)
    def test_finalization_preserves_stop_during_step(self):
        def step(key):self.c.event('stop','stop',{},self.c.state()['revision'])
        self.c.finalize({'archive':step});self.assertTrue(self.c.state()['stop'])
    def test_exit_zero_does_not_mean_goal_complete(self):
        props=dict(LoadState='loaded',Result='success',ExecMainStatus='0',ControlGroup='')
        m={'complete':False,'actual_config':{'target_decisions':100},'last_training_progress':{'stage':'checkpointed_archive_backpressure','unique_PPO_trained_decisions':50}}
        self.assertEqual(outcome(m,props,identity_verified=True,checkpoint_verified=True),'checkpointed_backpressure')
        m['complete']=True;self.assertNotEqual(outcome(m,props,identity_verified=True,checkpoint_verified=True),'goal_complete')
        self.assertEqual(outcome(m,props,identity_verified=False,checkpoint_verified=True),'unreconciled')
        self.assertEqual(outcome(m,props,identity_verified=True,checkpoint_verified=False),'integrity_failure')
    def test_prospective_limits_only_and_pressure(self):
        self.assertFalse(future_policy({})['apply_overlay']);self.assertEqual(future_policy({'efficiency_policy_schema':2})['stop_reasons'],[])
        self.assertEqual(future_policy({'efficiency_policy_schema':2},user_stop=True)['stop_reasons'],['user_stop'])
        args=dict(gpu_index=6,visible_count=1,free_bytes=4*2**30,own_peak_bytes=3*2**30,own_allocated_bytes=2*2**30)
        self.assertEqual(gpu_pressure(**args,other_compute_pids=[123]),'continue')
        self.assertEqual(gpu_pressure(**{**args,'free_bytes':0}),'checkpoint_reduce_load')
        self.assertEqual(gpu_pressure(**args,oom=True),'checkpoint_reduce_load')
        self.assertEqual(gpu_pressure(**{**args,'gpu_index':0}),'stop_identity_or_scope')


class ArchiveTests(unittest.TestCase):
    setUp=StoreCase.setUp
    tearDown=StoreCase.tearDown
    def archive(self,fault=lambda stage:None):
        transport=LocalBundleTransport(self.o,self.root/'local-archive',minimum_free_bytes=0,fault=fault)
        return AsyncArchive(self.root/'outbox.json','fixture-run',1,transport,validate),transport
    def test_network_failure_retry_and_lost_ACK(self):
        refs=[self.o.put(lambda s:s.write(b'abc'*100),1000)]
        def lost(stage):
            if stage=='after_receive_before_ACK':raise ConnectionError('ACK lost')
        a,t=self.archive(lost);a.queue(refs)
        try:
            a.pump()
            while not a.future.done():time.sleep(.005)
            with self.assertRaises(ConnectionError):a.reap()
            self.assertEqual(a.pending()['objects'],1);t.fault=lambda stage:None;a.drain();self.assertEqual(a.pending()['objects'],0)
        finally:a.close()
        a,t=self.archive()
        try:self.assertEqual(a.pending()['objects'],0)
        finally:a.close()
    def test_duplicate_ACK_and_partial_ACK_set_rejected(self):
        a,t=self.archive();refs=[self.o.put(lambda s:s.write(b'abc'),100)]
        a.queue(refs);original=a.transfer;a.transfer=lambda rows,stop:original(rows,stop)*2
        try:
            a.pump()
            while not a.future.done():time.sleep(.005)
            with self.assertRaises(ValueError):a.reap()
            self.assertEqual(a.pending()['objects'],1)
        finally:a.close()
    def test_bounded_bundle_preserves_every_object(self):
        a,t=self.archive();refs=[self.o.put(lambda s,i=i:s.write(bytes([i])*1000),2000) for i in range(4)]
        try:a.queue(refs);a.drain();self.assertEqual(a.pending()['objects'],0);self.assertEqual(t.stats['batches'],1);self.assertEqual(t.stats['objects'],4)
        finally:a.close()
    def test_transient_vs_sustained_backpressure(self):
        kw=dict(space_headroom=10000,reserved_next_commit=1000,production_Bps=100,consumption_Bps=100,pending_bytes=1000,oldest_age_seconds=1)
        self.assertEqual(watermarks(**kw)['action'],'continue')
        self.assertEqual(watermarks(**{**kw,'oldest_age_seconds':601})['action'],'pause_and_drain')
        self.assertEqual(watermarks(**{**kw,'pending_bytes':10000})['action'],'checkpointed_backpressure')
    def test_600_means_completed_commit_and_inflight_exclusion(self):
        now=[0];c=Cadence(clock=lambda:now[0]);now[0]=539;self.assertFalse(c.must_checkpoint());now[0]=540
        self.assertEqual(c.interrupt_inflight(9,[6,7,8])['optimized_decisions_credit'],0)
        with self.assertRaises(ValueError):c.interrupt_inflight(8,[8])
        now[0]=599;self.assertTrue(c.committed()['within_600_seconds']);now[0]=1200;self.assertFalse(c.committed()['within_600_seconds'])


if __name__=='__main__':unittest.main(verbosity=2)
