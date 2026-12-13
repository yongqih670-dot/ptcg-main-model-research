import unittest,time,io,json,tempfile
import hashlib,sys,types
from pathlib import Path
from unittest.mock import Mock,patch
from ptcg_lab.tr16_transport import ReconnectingStream,admitted,SPEC
from ptcg_lab.ssh_stream import read_response
from ptcg_lab import server_trial_agent

class TransportTests(unittest.TestCase):
 def test_real_reattachment_initializes_base_status_capacity_dependency(self):
  import ptcg_lab.server_workspace as workspace
  import ptcg_lab.systemd_job as jobs
  from ptcg_lab.io import sha256
  with tempfile.TemporaryDirectory() as td:
   root=Path(td).resolve();job=root/'jobs/test_owned_TR16_run';job.mkdir(parents=True);(root/'control').mkdir()
   identity={'unit':'owned','invocation_id':'a'*32,'start_monotonic':'123','host_boot_id':'b'*32}
   deadline=time.time()+600;lease={'run_id':job.name,'lease_epoch':99,'unit':'owned','identity':identity,'deadline_unix':deadline}
   manifest={'active_clock_scope':{'hard_deadline_unix':deadline}}
   raw=json.dumps(manifest).encode();(job/'training-manifest.raw.json').write_bytes(raw)
   (job/'identity.json').write_text(json.dumps(identity));(job/'ticket.json').write_text(json.dumps(dict(lease,project_root=str(root))))
   (root/'control/lease.json').write_text(json.dumps({k:lease[k] for k in ['run_id','lease_epoch','unit']}))
   (job/'transport-attachment.json').write_text(json.dumps({'run_id':job.name,'epoch':99,'identity':identity,'token':'c'*32,'previous_token':None}))
   checkers={}
   for name in ['systemd_job','archive_outbox','tr16_transport']:
    p=job/'control/ptcg_lab'/(name+'.py');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'# pinned fixture');checkers['ptcg_lab/'+name+'.py']=sha256(p)
   fcntl=types.SimpleNamespace(flock=lambda *a:None,LOCK_EX=1)
   real_read=Path.read_text
   def read(path,*a,**kw):
    if path.as_posix()=='/proc/sys/kernel/random/boot_id':return identity['host_boot_id']
    return real_read(path,*a,**kw)
   with patch.dict(sys.modules,{'fcntl':fcntl}):
    from ptcg_lab import server_environment_agent as base
    agent=server_trial_agent.make_agent({'ROOT':root,'write_path':lambda p:p,'atomic':lambda p,v:p.write_text(json.dumps(v)),'digest':sha256,'Agent':base.Agent})
    with patch.object(base,'ROOT',root),patch.object(server_trial_agent.os,'getuid',return_value=job.stat().st_uid,create=True),patch.object(Path,'read_text',read),patch('ptcg_lab.tr16_transport.admitted',return_value=True),patch.object(jobs,'inspect_service',return_value={'ControlGroup':''}),patch.object(jobs,'identity',return_value=identity),patch.object(jobs,'terminal',return_value=False),patch.object(workspace,'admit',return_value={'checked':True}) as admit,patch.object(server_trial_agent.signal,'alarm',create=True):
     agent.attach_live({'lease':lease,'manifest_sha256':hashlib.sha256(raw).hexdigest(),'source_checker_hashes':checkers,'previous_tokens':['c'*32],'next_token':'d'*32})
     result=agent.status();self.assertEqual(result['capacity'],{'checked':True});admit.assert_called_once_with(root,0)
 def test_opt_in_scope_rejects_other_stage_changed_target_or_extra_time(self):
  from ptcg_lab.tr16_scope import AUTH,TARGET
  import copy
  m={'TR16_transport_reconnect':dict(SPEC),'new_diagnostic_identity':'TR16','mode':'derived_scientific',
   'TR13_runtime_scope':{'authorization':AUTH,'absolute_unique_target':TARGET,'CPU_quota_cores':4,
    'memory_max_bytes':48*2**30,'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'execution_limit_seconds':28800},
   'active_clock_scope':{'execution_limit_seconds':28800,'hard_window_seconds':86400,'job_started_unix':1,'hard_deadline_unix':86401}}
  self.assertTrue(admitted(m));self.assertFalse(admitted({}))
  v=copy.deepcopy(m);v['new_diagnostic_identity']='TR15';self.assertFalse(admitted(v))
  v=copy.deepcopy(m);v['TR13_runtime_scope']['absolute_unique_target']+=1
  with self.assertRaises(ValueError):admitted(v)
  v=copy.deepcopy(m);v['active_clock_scope']['execution_limit_seconds']=28801;self.assertFalse(admitted(v))
  v=copy.deepcopy(m);v['active_clock_scope']['hard_window_seconds']=86401;self.assertFalse(admitted(v))
 def setup_channel(self):
  lease={'run_id':'test_owned_TR16_run','lease_epoch':98,'identity':{'invocation_id':'original'}}
  old=Mock();old.request.side_effect=EOFError('Truncated SSH response frame')
  records=[];channels=[]
  def connect():
   channel=Mock();channels.append(channel)
   def request(op,body=None,**kw):
    if op=='attach_live':return {'identity':lease['identity'],'transport_connection_token':body['next_token'],'terminal':False}
    return {'payload':'complete'}
   channel.request.side_effect=request;return channel
  proxy=ReconnectingStream(old,connect,lease,'manifest',{},'a'*32,time.time()+600,records.append)
  return proxy,old,channels,records
 def test_truncated_frame_rejected_then_same_chunk_on_new_channel(self):
  with self.assertRaises(EOFError):read_response(io.BytesIO(b'{"sequence":4,"ok":true}'))
  proxy,old,channels,records=self.setup_channel();body={'object_sequence':12,'offset':1048576,'count':1048576}
  self.assertEqual(proxy.request('archive_chunk',body),{'payload':'complete'})
  self.assertEqual([c.args[0] for c in channels[0].request.call_args_list],['attach_live','archive_chunk'])
  self.assertEqual(channels[0].request.call_args_list[-1].args[1],body)
  self.assertEqual(old.request.call_count,1);old.close.assert_called_once()
 def test_ack_response_loss_replays_only_identical_full_ack(self):
  proxy,old,channels,_=self.setup_channel();ack={'ack':{'sha256':'verified','sequence':12,'bytes':7}}
  proxy.request('archive_ack',ack)
  self.assertEqual(channels[0].request.call_args_list[-1].args,('archive_ack',ack))
 def test_identity_mismatch_never_replays_or_initializes(self):
  proxy,old,_,_=self.setup_channel();new=Mock();new.request.return_value={'identity':{'invocation_id':'other'},'transport_connection_token':'x'}
  proxy.connect=lambda:new
  with self.assertRaises(ValueError):proxy.request('status')
  self.assertEqual([c.args[0] for c in new.request.call_args_list],['attach_live'])
 def test_uncertain_mutating_operation_and_wrong_sequence_never_reconnect(self):
  for op in ('start','initialize','chunk','commit','close'):
   proxy,old,channels,_=self.setup_channel()
   with self.assertRaises(EOFError):proxy.request(op)
   self.assertEqual(channels,[])
  proxy,old,channels,_=self.setup_channel();old.request.side_effect=ValueError('SSH response sequence differs')
  with self.assertRaises(ValueError):proxy.request('archive_chunk')
  self.assertEqual(channels,[])
 def test_three_attempt_cap_and_original_deadline(self):
  proxy,old,_,_=self.setup_channel();new=Mock();new.request.side_effect=EOFError();proxy.connect=Mock(return_value=new)
  with patch('ptcg_lab.tr16_transport.time.sleep'):
   with self.assertRaises(RuntimeError):proxy.request('status')
  self.assertEqual(proxy.connect.call_count,3)
  self.assertLessEqual(len(new.request.call_args_list[-1].args[1]['previous_tokens']),3)
  proxy,old,channels,_=self.setup_channel();deadline=time.time()+20;proxy.deadline=deadline
  with self.assertRaises(RuntimeError):proxy.request('status')
  self.assertEqual(channels,[]);self.assertEqual(proxy.deadline,deadline)
 def test_lost_attachment_response_uses_distinct_endpoint_token(self):
  proxy,old,_,_=self.setup_channel();calls=[];first=Mock();second=Mock()
  def response(op,body=None,**kw):
   calls.append((op,body))
   if op=='attach_live':
    if len(calls)==1:raise EOFError('attachment response lost after commit')
    return {'identity':proxy.lease['identity'],'transport_connection_token':body['next_token'],'terminal':False}
   return {'complete':True}
  first.request.side_effect=response;second.request.side_effect=response;proxy.connect=Mock(side_effect=[first,second])
  with patch('ptcg_lab.tr16_transport.time.sleep'):self.assertTrue(proxy.request('status')['complete'])
  one,two=[body for op,body in calls if op=='attach_live']
  self.assertNotEqual(one['next_token'],two['next_token']);self.assertIn(one['next_token'],two['previous_tokens'])
 def test_server_disconnect_grace_yields_to_new_token_and_explicit_close_stops(self):
  class Base:
   def close(self):self.stopped=True
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);atomic=lambda p,v:p.write_text(json.dumps(v))
   agent=server_trial_agent.make_agent({'ROOT':root,'write_path':lambda p:p,'atomic':atomic,'digest':Mock(),'Agent':Base})
   agent.job=root;agent.ticket={'run_id':'test','lease_epoch':98,'deadline_unix':time.time()+600,'unit':'owned'}
   agent.manifest={'TR16_transport_reconnect':{}};agent.started=True;agent.handle={'invocation_id':'same'}
   agent.connection_nonce='a';agent.systemd=Mock();agent.stopped=False
   atomic(root/'transport-attachment.json',{'run_id':'test','epoch':98,'identity':agent.handle,'token':'b'})
   with patch('ptcg_lab.tr16_transport.admitted',return_value=True):agent.close()
   self.assertFalse(agent.stopped)
   agent.explicit_close=True;agent.close();self.assertTrue(agent.stopped)
 def test_server_no_takeover_still_stops_within_grace(self):
  class Base:
   def close(self):self.stopped=True
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);agent=server_trial_agent.make_agent({'ROOT':root,'write_path':lambda p:p,'atomic':Mock(),'digest':Mock(),'Agent':Base})
   agent.job=root;agent.ticket={'run_id':'test','lease_epoch':98,'deadline_unix':time.time()+600,'unit':'owned'}
   agent.manifest={'TR16_transport_reconnect':{}};agent.started=True;agent.handle={'invocation_id':'same'};agent.connection_nonce='a';agent.systemd=Mock();agent.stopped=False
   (root/'transport-attachment.json').write_text(json.dumps({'run_id':'test','epoch':98,'identity':agent.handle,'token':'a'}))
   agent.systemd.terminal.return_value=False
   with patch('ptcg_lab.tr16_transport.admitted',return_value=True),patch('ptcg_lab.server_trial_agent.time.monotonic',side_effect=[0,0,0,181]),patch('ptcg_lab.server_trial_agent.time.sleep'):
    agent.close()
   self.assertTrue(agent.stopped)

if __name__=='__main__':unittest.main()
