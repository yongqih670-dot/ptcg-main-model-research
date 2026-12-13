import copy,hashlib,importlib,importlib.util,itertools,json,os,sys,types,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
from test_candidate import ROOT,WORK,bc,cc,tx,ext,model,rollout,equal_tree
layout=importlib.import_module('candidate.tr17_candidate_layout')
flags=importlib.import_module('candidate.tr17_candidate_switches')
COMPONENT_FLAGS=tuple(k for k in flags.NAMES if k not in ('reference_core_parameters','source_restore_transaction','immutable_staging','archive_delta_transport'))
def load(name,relative):
 spec=importlib.util.spec_from_file_location(name,ROOT/relative);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

class RevisionTests(unittest.TestCase):
 def test_immutable_promotion_full_hash_corruption_and_logical_capacity(self):
  durable=importlib.import_module('candidate.fo_v2.durable');promotion=importlib.import_module('candidate.tr17_candidate_staging')
  for mode in ('valid','corrupt','collision'):
   folder=WORK/('promotion-'+mode);folder.mkdir();(folder/'series').mkdir();source=folder/'series/000000.json'
   data=b'owned-independent-canonical-bytes'*100;source.write_bytes(data);digest=hashlib.sha256(data).hexdigest()
   capacity=durable.Capacity(folder,16*2**20,free_reserve=0,metadata_reserve=0)
   evidence=durable.HashEvidence(folder);objects=types.SimpleNamespace(root=folder,capacity=capacity,evidence=evidence,stats={},stop=lambda:None)
   bridge=types.SimpleNamespace(objects=objects,reference_map={});destination=folder/'objects'/('data-'+digest+'.bin')
   if mode=='corrupt':source.write_bytes(b'x'*len(data))
   if mode=='collision':destination.parent.mkdir();destination.write_bytes(b'y'*len(data))
   if mode!='valid':
    with self.assertRaises(ValueError):promotion.stage(bridge,'series/000000.json',source,digest,len(data))
    self.assertFalse(bridge.reference_map);self.assertTrue(source.exists())
   else:
    before=capacity.used;ref=promotion.stage(bridge,'series/000000.json',source,digest,len(data))
    self.assertEqual(evidence.bytes_read,len(data));self.assertEqual(capacity.used-before,len(data));self.assertEqual(destination.stat().st_ino,source.stat().st_ino)
    evidence.verify({'path':'series/000000.json','sha256':digest,'bytes':len(data)});self.assertEqual(evidence.bytes_read,len(data))
    self.assertEqual(destination.read_bytes(),data);self.assertTrue(source.exists())
    destination.write_bytes(b'z'*len(data))
    with self.assertRaises(ValueError):evidence.verify(ref)

 def test_source_restore_transaction_rehashes_replaced_or_modified_objects(self):
  durable=importlib.import_module('candidate.fo_v2.durable');checkpoint=importlib.import_module('candidate.fo_v2.checkpoint')
  for mode in ('unchanged','replacement','rewrite_preserved_mtime'):
   folder=WORK/('source-transaction-'+mode);folder.mkdir()
   refs=[]
   for name,payload in [('model',{'model':{'weight':torch.tensor([1.])},'optimizer':{}}),('tail',{'version':1,'trained_decisions':2,'next_series_id':3,'rng':{}})]:
    path=folder/(name+'.pt');torch.save(payload,path);refs.append({'path':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size})
   body={'generation':1,'cursor':{'version':1,'trained_decisions':2,'next_series_id':3},'model':{'version':1,'object':refs[0]},'tail':refs[1],'references':[],'committed_unix':1}
   point=dict(body,commit_id=hashlib.sha256(durable.canonical(body)).hexdigest())
   durable.atomic_json(folder/'recovery-v2.json',{'schema':2,'run_id':'fixture','epoch':1,'points':[point]})
   objects=types.SimpleNamespace(root=folder,reader=None,evidence=durable.HashEvidence(folder))
   reader=checkpoint.Checkpoints(objects,'fixture',1)
   target=folder/refs[0]['path'];stat=target.stat()
   if mode=='unchanged':
    actual,_=reader.restore(reuse_validated=True);self.assertEqual(actual['model']['weight'].item(),1.)
   else:
    data=bytearray(target.read_bytes());data[-1]^=1
    if mode=='replacement':
     replacement=target.with_suffix('.replacement');replacement.write_bytes(data);os.replace(replacement,target)
    else:target.write_bytes(data);os.utime(target,ns=(stat.st_atime_ns,stat.st_mtime_ns))
    with self.assertRaises(ValueError):reader.restore(reuse_validated=True)
   with self.assertRaises(ValueError):reader.restore(reuse_validated=1)

 def test_reference_transfer_plan_rejects_unbound_model_source(self):
  net=model('candidate','B')
  with self.assertRaises(ValueError):flags.install_model(net,{'framework_candidate_switches':{'reference_core_parameters':True}})
  flags.install_model(net,{})
  self.assertIsNone(net.base._candidate_reference_parameter_names)

 def test_32_switch_combinations_A_B_outputs_and_layout_invalidation(self):
  for arm in ('A','B'):
   original=model('baseline',arm);ds=rollout(bc,original,arm);expected=bc.evaluate_decisions(original,ds,3)
   for bits in itertools.product((False,True),repeat=len(COMPONENT_FLAGS)):
    m=model('candidate',arm);flags.install_model(m,{'framework_candidate_switches':dict(zip(COMPONENT_FLAGS,bits))})
    self.assertTrue(equal_tree(expected,cc.evaluate_decisions(m,ds,3)))
   cache=layout.BatchLayouts();a=cache.get(ds,arm=='B');self.assertEqual(cache.get(ds,arm=='B'),a)
   self.assertEqual(cache.builds,1);self.assertEqual(cache.hits,1)
   changed=copy.deepcopy(ds);changed[0]['steps'][0]['target']=int((changed[0]['steps'][0]['target']+1)%5)
   cache.get(changed,arm=='B');self.assertEqual(cache.builds,2)
   self.assertLessEqual(cache.bytes,cache.maximum_bytes)
   if arm=='B':
    bad=copy.deepcopy(ds);bad[1]['sequence_index']=9
    with self.assertRaises(ValueError):cache.get(bad,True)
   # Row values are not cached: same metadata plan always consumes new rows.
   m=model('candidate',arm);flags.install_model(m,{'framework_candidate_switches':{'replay_layout':True}})
   changed=copy.deepcopy(ds);changed[0]['steps'][0]['rows'][0,33]+=.4
   self.assertTrue(equal_tree(bc.evaluate_decisions(original,changed,3),cc.evaluate_decisions(m,changed,3)))

 def test_sequence_cache_rng_batch_order_and_partial_ack_exact(self):
  baseline=importlib.import_module('baseline.tr17_transaction')
  for arm in ('A','B'):
   ds=rollout(cc,model('candidate',arm),arm);adv,ret=cc.gae(ds);a=baseline.begin(ds,adv,ret,4);b=copy.deepcopy(a)
   cache=layout.SequenceEnds();seed=np.random.get_state();left=[]
   while not a['finished']:
    ids=baseline.next_batch(a,2);left.append(ids.copy());baseline.acknowledge(a,ids,{'skipped_for_kl':False},2,len(ds))
   final=np.random.get_state();np.random.set_state(seed);right=[]
   while not b['finished']:
    ids=tx.next_batch(b,2,cache);right.append(ids.copy());tx.acknowledge(b,ids,{'skipped_for_kl':False},2,len(ds),cache)
   self.assertTrue(equal_tree(left,right));self.assertTrue(equal_tree(a,b));self.assertTrue(equal_tree(final,np.random.get_state()))
   if arm=='B':self.assertGreater(cache.hits,0)

 def test_actual_outbox_index_order_identity_and_operation_counts(self):
  base=importlib.import_module('baseline.tr17_outbox');candidate=importlib.import_module('candidate.tr17_outbox')
  qmod=importlib.import_module('candidate.tr17_candidate_queue');counts=[]
  for module,enabled in [(base,False),(candidate,True)]:
   namespace='candidate' if enabled else 'baseline'
   aliases=patch.dict(sys.modules,{'ptcg_lab':sys.modules[namespace],
      'ptcg_lab.bounded_read':importlib.import_module(namespace+'.bounded_read')})
   aliases.start();self.addCleanup(aliases.stop)
   folder=WORK/('q-new' if enabled else 'q-old');folder.mkdir();(folder/'series').mkdir()
   out=module.TR17Outbox(folder,folder.name,1,optimizations={'outbox_cache':True});out._candidate_queue_index=enabled
   refs=[]
   for i in range(24):
    p=folder/'series'/f'{i:06d}.json';p.write_text(json.dumps({'local_fixture':i}))
    digest=hashlib.sha256(p.read_bytes()).hexdigest();refs.append({'path':p.relative_to(folder).as_posix(),'sha256':digest,'bytes':p.stat().st_size});out.queue(refs[-1]['path'],digest)
   visited=[0]
   class Rows(list):
    def __iter__(self):
     for value in super().__iter__():visited[0]+=1;yield value
   original=out.records
   out.records=lambda:Rows(original())
   commits=[]
   def keepalive(seconds):commits.append(seconds)
   result=out.queue_recovery({'archive_references':refs,'prefix':refs[0],'pending':refs[-2:]},keepalive=keepalive)
   self.assertEqual([r['object'] for r in result],[r['path'] for r in refs]);self.assertEqual(len(commits),len(refs))
   counts.append(visited[0]);self.assertEqual(out.pending()['pending_objects'],24)
   changed=folder/refs[0]['path'];changed.write_text('changed')
   with self.assertRaises(ValueError):out.queue_recovery({'archive_references':refs,'prefix':refs[0],'pending':[]})
  self.assertLess(counts[1],counts[0])
  (WORK/'outbox-operation-counts.json').write_text(json.dumps({'baseline_row_visits':counts[0],'candidate_row_visits':counts[1],'objects':24,'scope':'Synthetic queue CPU metadata operations only; full checks retained; not end-to-end performance'}))
  rows=[{'run_id':'r','lease_epoch':1,'sequence':0,'object':'a','sha256':'a'*64,'bytes':1,'file_identity':[1,2]}]
  index=qmod.RowIndex(rows);rows[0]['sha256']='b'*64
  with self.assertRaises(ValueError):index.find('a')

 def test_checkpoint_reference_plan_is_within_one_save_and_exact(self):
  module=importlib.import_module('candidate.framework_v2_training')
  source=(ROOT/'candidate/ptcg_lab/framework_v2_training.py').read_text()
  self.assertIn('candidate_pending = pending_digests',source)
  # Real pending_digests validates the exact live reference set; no file/hash
  # checks are stubbed away in production. This fixture tests pure-plan equality.
  state={'live_expected':[{'trajectory_path':'rollouts/a.pt','trajectory_sha256':'a'*64,'series_id':3,'summary_sha256':'b'*64}]}
  a=module.pending_digests(state);b=module.pending_digests(state)
  self.assertEqual(a,b);required=dict(a);required['prefix']='c'*64
  self.assertNotIn('prefix',a)

 def test_fixed_replay_adapter_same_partial_and_missing_ACK_failure(self):
  replay=load('fixed_replay_v2','interfaces/replay_adapter.py')
  net=model('candidate','B');flags.install_model(net,{'framework_candidate_switches':{k:True for k in COMPONENT_FLAGS}})
  ds=rollout(cc,net,'B');adv,ret=cc.gae(ds);cursor=tx.begin(ds,adv,ret,4);opt=cc.optimizer_for(net)
  state=np.random.get_state();probe=copy.deepcopy(cursor);ids=tx.next_batch(probe,2).tolist();np.random.set_state(state)
  points=[];guards=[]
  def commit(*args):
   p={'commit_id':str(len(points)+1),'full_hash_ACK':True};points.append(p);return p
  settings={'epochs':2,'clip':.2,'entropy_coefficient':.01,'value_loss_coefficient':.5,'max_grad_norm':.5,'target_kl':None}
  report=replay.run_fixed(cc,tx,net,opt,ds,cursor,settings,3,expected_indices=[ids],guard=lambda *a:guards.append(a),
    commit=commit,verify_ack=lambda r:r['full_hash_ACK'],sequence_cache=layout.SequenceEnds())
  self.assertEqual(report['science_credit'],0);self.assertEqual(len(points),2);self.assertEqual(cursor['positive_optimizer_steps'],1)
  self.assertTrue(all(g[1:]==(800,240) for g in guards))
  probe=copy.deepcopy(cursor);state=np.random.get_state();ids=tx.next_batch(probe,2).tolist();np.random.set_state(state)
  with self.assertRaisesRegex(RuntimeError,'ACK'):
   replay.run_fixed(cc,tx,net,opt,ds,cursor,settings,3,expected_indices=[ids],guard=lambda *a:None,commit=commit,verify_ack=lambda r:False)

 def test_concrete_adapter_dry_run_original_receipts_failure_and_source_drift(self):
  adapter=load('controller_v2','interfaces/controlled_adapter.py')
  project=WORK/'adapter';(project/'scripts').mkdir(parents=True);(project/'.venv/Scripts').mkdir(parents=True)
  entry=project/'scripts/run_experiment.py';entry.write_text('# synthetic exact CLI entry; never execute')
  python=project/'.venv/Scripts/python.exe';python.write_bytes(b'never execute fixture')
  config={'engineering_only':True,'new_scientific_training':False,'maximum_attempts':1}
  path=project/'config.json';path.write_text(json.dumps(config))
  ref=lambda p:{'path':p.relative_to(project).as_posix(),'sha256':adapter.sha(p)}
  request={'schema':2,'scope':adapter.SCOPE,'config':ref(path),'controlled_entry':ref(entry),'label':'candidate-fixture','wall_seconds':30,'project_python':str(python)}
  prepared=adapter.plan(request,project);self.assertNotIn('--research',prepared['command']);self.assertNotIn('--resume',prepared['command'])
  self.assertEqual(prepared['status'],'DRY_RUN_ONLY')
  with self.assertRaises((KeyError,ValueError)):adapter.execute(request,project=project,launch=lambda *a:self.fail('must not launch'))
  run=project/'runs/fixture';run.mkdir(parents=True);(run/'config.json').write_text(json.dumps(config))
  (run/'attempts.json').write_text(json.dumps([{'exit_code':0}]))
  (run/'metrics.json').write_text(json.dumps({'complete':True,'engineering_only':True,'scientific_decision_credit':0}))
  report=adapter.reconcile(project,request,0,[json.dumps({'run_id':'fixture'})]);self.assertTrue(report['complete'])
  for lines in [[],['{}'],[json.dumps({'run_id':'fixture'}),json.dumps({'run_id':'other'})]]:
   with self.assertRaises(RuntimeError):adapter.reconcile(project,request,0,lines)
  with self.assertRaises(ValueError):adapter.reconcile(project,request,2,[json.dumps({'run_id':'fixture'})])
  entry.write_text('changed')
  with self.assertRaisesRegex(ValueError,'changed'):adapter.plan(request,project)
  entry.write_text('# synthetic exact CLI entry; never execute');config['forward_phase']='TR17';path.write_text(json.dumps(config));request['config']=ref(path)
  with self.assertRaisesRegex(ValueError,'Closed TR17'):adapter.plan(request,project)

 def test_common_instrumentation_partition_and_exception_rollback(self):
  instrument=load('timing_v2','instrumentation.py');timer_mod=importlib.import_module('candidate.phase_timing');timer=timer_mod.Timer()
  fake=types.SimpleNamespace(logical_bytes=lambda path:4,owned_root=lambda *a:1,admit=lambda *a:2)
  before=fake.logical_bytes
  with self.assertRaises(RuntimeError):
   with instrument.install({'server_workspace':fake},timer):
    self.assertEqual(fake.logical_bytes('.'),4);raise RuntimeError('fixture')
  self.assertIs(fake.logical_bytes,before);calibration=instrument.calibrate(timer,100)
  report=timer.report();self.assertLess(abs(report['exclusive_partition_residual_seconds']),1e-8)
  self.assertEqual(report['calls']['capacity_tree_enumeration'],1);self.assertTrue(calibration['not_a_performance_result'])

if __name__=='__main__':unittest.main()
