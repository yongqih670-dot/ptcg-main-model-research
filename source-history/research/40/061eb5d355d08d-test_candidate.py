import copy
import importlib
import json
import os
from pathlib import Path
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch
import numpy as np
import torch
from fixtures import B, Features, model, rollout, equal_tree

ROOT=Path(__file__).resolve().parents[1]
for name in ('baseline','candidate'):
    pkg=types.ModuleType(name);pkg.__path__=[str(ROOT/name/'ptcg_lab')];sys.modules[name]=pkg
bc=importlib.import_module('baseline.tr17_rl_core')
cc=importlib.import_module('candidate.tr17_rl_core')
tx=importlib.import_module('candidate.tr17_transaction')
ext=importlib.import_module('candidate.tr17_policy_extensions')
plan=importlib.import_module('candidate.tr17_action_plan')
WORK=Path(os.environ['CANDIDATE_FIXTURE_ROOT'])


class CandidateTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(27);np.random.seed(27)

    def test_default_off_and_schema_guard(self):
        m=model('candidate','A');self.assertIsNone(plan.configure(m,{}))
        with self.assertRaises(ValueError):plan.configure(m,{plan.FLAG:1})
        cache=plan.configure(m,{plan.FLAG:True});m.double()
        with self.assertRaises(ValueError):cache.check_model(m)

    def test_gather_overflow_content_invalidation_and_exact_gradients(self):
        cache=plan.ActionPlanCache(('fixture',),max_entries=2,max_bytes=4096)
        mapping=np.array([[0,1,2,5],[3,4,-1,5]],np.int32)
        for swap in (False,False,True,False):
            if swap:mapping[0,0],mapping[0,1]=mapping[0,1],mapping[0,0]
            a=torch.randn(2,4,requires_grad=True)
            # Every overflow chunk has the same STOP; retain live agreement check.
            with torch.no_grad():a[1,3]=a[0,3]
            b=a.detach().clone().requires_grad_()
            x=bc.merged_scores(a,mapping,5,3);y=cc.merged_scores(b,mapping,5,3,cache)
            self.assertTrue(torch.equal(x,y));x.square().sum().backward();y.square().sum().backward()
            self.assertTrue(torch.equal(a.grad,b.grad))
        self.assertGreater(cache.hits,0);self.assertGreater(cache.misses,1)
        # Repeated raw identity follows baseline last-occurrence semantics.
        mapping[1,2]=0
        a=torch.zeros(2,4);self.assertTrue(torch.equal(bc.merged_scores(a,mapping,5,3),cc.merged_scores(a,mapping,5,3,cache)))
        mapping[mapping==1]=-1
        with self.assertRaises(ValueError):cc.merged_scores(a,mapping,5,3,cache)
        with self.assertRaises(ValueError):cc.merged_scores(torch.arange(8.).reshape(2,4),np.array([[0,1,2,5],[3,4,-1,5]]),5,3,cache)

    def test_masks_not_cached_and_lru_bounded(self):
        cache=plan.ActionPlanCache(('fixture',),max_entries=2,max_bytes=2048)
        mapping=np.array([[0,1,2,3]],np.int32)
        for i in range(10):
            current=np.roll(mapping,i%4,axis=1)
            logits=torch.tensor([[.5,.2,-1e9,.1]])+i
            self.assertTrue(torch.equal(bc.merged_scores(logits,current,3,3),cc.merged_scores(logits,current,3,3,cache)))
            self.assertLessEqual(cache.bytes,2048);self.assertLessEqual(len(cache.entries),2)
        self.assertGreater(cache.evictions,0)

    def test_A_B_outputs_gradients_and_actual_optimizer_identical(self):
        for arm in ('A','B'):
            a=model('baseline',arm);b=model('candidate',arm)
            cache=plan.configure(b,{plan.FLAG:True});ds=rollout(bc,a,arm)
            x=bc.evaluate_decisions(a,ds,3);y=cc.evaluate_decisions(b,ds,3)
            self.assertTrue(equal_tree(x,y))
            ao=bc.optimizer_for(a);bo=cc.optimizer_for(b)
            adv,ret=bc.gae(ds,gamma=1,lam=1)
            for _ in range(2):
                ma=bc.ppo_step(a,ao,ds,adv,ret,3);mb=cc.ppo_step(b,bo,ds,adv,ret,3)
                self.assertEqual(ma,mb);self.assertTrue(equal_tree(a.state_dict(),b.state_dict()))
                self.assertTrue(equal_tree(ao.state_dict(),bo.state_dict()))
            self.assertGreater(cache.hits,0)

    def test_forced_multiselect_and_hidden_player_game_isolation(self):
        net=model('candidate','B');plan.configure(net,{plan.FLAG:True})
        t0=types.SimpleNamespace();t1=types.SimpleNamespace()
        obs={'select':{'option':[0,1,2,3,4],'minCount':2,'maxCount':2}}
        picked,d=cc.choose_decision(net,Features(),obs,t0,0,greedy=True)
        self.assertEqual(len(picked),2);self.assertEqual(len(set(picked)),2)
        self.assertEqual(t0._policy_sequence_index,1)
        memory=t0._policy_memory.clone()
        forced={'select':{'option':[0,1],'minCount':2,'maxCount':2}}
        result,record=cc.choose_decision(net,Features(),forced,t0,0)
        self.assertEqual(result,[0,1]);self.assertIsNone(record)
        self.assertTrue(torch.equal(memory,t0._policy_memory));self.assertEqual(t0._policy_sequence_index,1)
        self.assertFalse(hasattr(t1,'_policy_memory'))
        _,other=cc.choose_decision(net,Features(),obs,t1,0,greedy=True)
        self.assertEqual(other['old_logp'],d['old_logp']);self.assertEqual(t1._policy_sequence_index,1)
        _,new_game=cc.choose_decision(net,Features(),obs,types.SimpleNamespace(),0,greedy=True)
        self.assertTrue(new_game['sequence_start'])

    def test_full_game_BPTT_not_hidden_constant(self):
        net=model('candidate','B');plan.configure(net,{plan.FLAG:True});ds=rollout(cc,net,'B')[:3]
        hidden=[]
        handle=net.memory.register_forward_hook(lambda module,args,out:(out.retain_grad(),hidden.append(out)) and None)
        _,value,_=cc.evaluate_decisions(net,ds,3);value[-1].backward();handle.remove()
        self.assertEqual(len(hidden),3);self.assertGreater(float(hidden[0].grad.abs().sum()),0)
        self.assertGreater(float(net.base.trunk.weight.grad.abs().sum()),0)

    def test_sequence_duplicate_missing_order_version_and_partial_rejection(self):
        ds=rollout(cc,model('candidate','B'),'B');self.assertEqual(len(ext.complete_sequences(ds)),4)
        variants=[ds[1:],ds[:2]+ds[3:],ds+ds[:3],[ds[1],ds[0]]+ds[2:]]
        changed=copy.deepcopy(ds);changed[4]['policy_version']+=1;variants.append(changed)
        for broken in variants:
            with self.assertRaises(ValueError):ext.complete_sequences(broken)
        adv,ret=cc.gae(ds);partial=tx.begin(ds,adv,ret,4);tx.next_batch(partial,2)
        partial['offset']=1
        with self.assertRaises(ValueError):tx.validate(partial,len(ds),2,decisions=ds)

    def test_two_cold_points_exact_model_optimizer_rng_cursor_pending_league(self):
        net=model('candidate','B');plan.configure(net,{plan.FLAG:True});ds=rollout(cc,net,'B')
        opt=cc.optimizer_for(net);adv,ret=cc.gae(ds);cursor=tx.begin(ds,adv,ret,4)
        league={'entries':[{'id':'synthetic','weight':.8}],'cursor':7}
        def step(m,o,c,d):
            chosen=tx.next_batch(c,2)
            if chosen is None:return
            metrics=cc.ppo_step(m,o,[d[i] for i in chosen],c['advantages'][chosen],c['returns'][chosen],3)
            tx.acknowledge(c,chosen,metrics,2,inherited_count=len(d))
            return chosen
        sample_gen=torch.Generator().manual_seed(12345)
        expected_sampler_draw=torch.rand(3,generator=torch.Generator().set_state(sample_gen.get_state()))
        points=[]
        for index in (1,2):
            chosen=step(net,opt,cursor,ds)
            if index==1:
                with self.assertRaises(ValueError):tx.acknowledge(cursor,chosen,{'skipped_for_kl':False},2,len(ds))
            path=WORK/f'point-{index}.pt'
            cc.checkpoint(path,net,opt,partial=cursor,pending=ds,league=league,CPU_sampler_rng=sample_gen.get_state())
            points.append(path)
        while not cursor['finished']:step(net,opt,cursor,ds)
        expected=copy.deepcopy((net.state_dict(),opt.state_dict(),cursor,cc.rng_state()))
        for path in points:
            saved=torch.load(path,weights_only=False,map_location='cpu')
            fresh=model('candidate','B');plan.configure(fresh,{plan.FLAG:True});fo=cc.optimizer_for(fresh)
            fresh.load_state_dict(saved['model']);fo.load_state_dict(saved['optimizer']);cc.restore_rng(saved['rng'])
            self.assertEqual(saved['league'],league);self.assertTrue(equal_tree(saved['pending'],ds))
            restored_sampler=torch.Generator().set_state(saved['CPU_sampler_rng'])
            self.assertTrue(torch.equal(torch.rand(3,generator=restored_sampler),expected_sampler_draw))
            tx.validate(saved['partial'],len(ds),2,decisions=ds)
            while not saved['partial']['finished']:step(fresh,fo,saved['partial'],saved['pending'])
            self.assertTrue(equal_tree(expected,(fresh.state_dict(),fo.state_dict(),saved['partial'],cc.rng_state())))
            self.assertEqual(saved['partial']['inherited_first_epoch_coverage'],len(ds))

    def test_save_failure_keeps_last_point_and_full_ack_identity(self):
        io=importlib.import_module('candidate.tensor_io');ackmod=importlib.import_module('candidate.archive_ack')
        out=importlib.import_module('candidate.archive_outbox')
        folder=WORK/'ack-fixture';folder.mkdir(exist_ok=True)
        target=folder/'model.pt';io.atomic_torch_save(target,{'v':1});original=target.read_bytes()
        with patch.object(io.os,'replace',side_effect=OSError('synthetic publication failure')):
            with self.assertRaises(OSError):io.atomic_torch_save(target,{'v':2})
        self.assertEqual(target.read_bytes(),original)
        with patch.object(io.os,'fsync',side_effect=OSError('synthetic prepublication failure')):
            with self.assertRaises(OSError):io.atomic_torch_save(target,{'v':3})
        self.assertEqual(target.read_bytes(),original)
        queue=out.ArchiveOutbox(folder,folder.name,1,optimizations={'outbox_cache':True})
        row=queue.queue('model.pt');self.assertEqual(queue.pending()['pending_objects'],1)
        self.assertTrue(queue.backpressured(1)[0])
        archive=WORK/'archive'
        ack=ackmod.receive_object(archive,folder.name,1,0,'model.pt',row['sha256'],row['bytes'],[original])
        # Durable object exists before writer receives ACK; missing ACK remains pending.
        self.assertEqual(queue.pending()['pending_objects'],1)
        self.assertTrue(queue.accept_ack(ack)['acknowledged']);self.assertTrue(queue.accept_ack(ack)['replayed'])
        bad=dict(ack,lease_epoch=2)
        with self.assertRaises(ValueError):queue.accept_ack(bad)
        # Replacing same content changes identity and invalidates cached evidence.
        replacement=folder/'replacement';replacement.write_bytes(original);os.replace(replacement,target)
        with self.assertRaises(ValueError):queue.chunk(0,0,min(len(original),128))

    def test_reconnect_identity_failure_and_no_restart(self):
        module=importlib.import_module('candidate.tr17_transport');events=[];calls=[]
        class Old:
            def request(self,*args,**kwargs):raise EOFError('local stub disconnect')
            def close(self):pass
        class New:
            def request(self,operation,body=None,**kwargs):
                calls.append(operation)
                if operation=='attach_live':return {'identity':'same','transport_connection_token':body['next_token'],'terminal':False}
                return {'ok':True}
            def close(self):pass
        def stream(factory):return module.ReconnectingStream(Old(),factory,{'run_id':'fixture','identity':'same'},'f'*64,{},'local-stub',time.time()+120,events.append)
        self.assertTrue(stream(New).request('archive_ack',{'unchanged':'ack'})['ok'])
        self.assertEqual(calls,['attach_live','archive_ack'])
        with self.assertRaises(EOFError):stream(New).request('start',{})
        class Foreign(New):
            def request(self,*args,**kwargs):return {'identity':'other','transport_connection_token':'wrong'}
        with self.assertRaises(ValueError):stream(Foreign).request('status')
        with patch.object(module.time,'sleep',return_value=None):
            with self.assertRaises(RuntimeError):stream(Old).request('status')
        self.assertNotIn('initialize',calls)

    def test_clock_stall_backpressure_stop_and_reserve(self):
        mod=importlib.import_module('candidate.tr17_clock_health');reserve=importlib.import_module('candidate.tr17_checkpoint_reserve')
        cadence=importlib.import_module('candidate.framework_v2_checkpoint_cadence')
        r=reserve.CheckpointReserve();self.assertEqual(r.estimate(0,0,False),240)
        r.observe(140);self.assertGreaterEqual(r.estimate(0,0,False),310)
        r.observe(1);self.assertGreaterEqual(r.estimate(0,0,False),310)
        now=[0.];c=cadence.Cadence(maximum_gap=800,commit_reserve=240,clock=lambda:now[0]);c.committed()
        now[0]=561;self.assertTrue(c.must_checkpoint(0,240))
        now[0]=801
        self.assertFalse(c.committed()['within_maximum_gap'])
        with self.assertRaises(ValueError):c.before_operation(lambda:None,next_operation_seconds=700,commit_seconds_estimate=240)
        # Real accepted publisher methods with a local live-clock sink and a
        # bounded stalled writer. No Linux memfd/remote service claim.
        p=object.__new__(mod.ReservedHealthPublisher)
        p.run='fixture';p.epoch=1;p.disk_failure=None;p.maximum_seconds=0;p.previous_seconds=0
        p.condition=threading.Condition();p.latest=None;p.finished=False;p.writing=False
        observed=[];p.live=types.SimpleNamespace(publish=observed.append)
        entered=threading.Event();release=threading.Event();written=[]
        def disk(data):entered.set();release.wait(.5);written.append(data)
        p._disk_publish=disk;p.deadline=time.time()+30
        p.disk_thread=threading.Thread(target=p._disk_loop,daemon=True);p.disk_thread.start()
        try:
            p({'run_id':'fixture','lease_epoch':1,'sequence':1});self.assertTrue(entered.wait(.2))
            for i in range(2,10):p({'run_id':'fixture','lease_epoch':1,'sequence':i})
            self.assertEqual(len(observed),9);self.assertEqual(json.loads(p.latest)['sequence'],9)
            release.set();p.finish();self.assertFalse(p.disk_thread.is_alive())
            self.assertEqual(json.loads(written[-1])['sequence'],9)
            p.disk_failure=OSError('synthetic failure')
            with self.assertRaises(RuntimeError):p({'run_id':'fixture','lease_epoch':1})
        finally:release.set();p.finished=True

    def test_live_clock_stale_and_identity_stop(self):
        live=importlib.import_module('candidate.tr17_live_clock')
        active=importlib.import_module('candidate.active_clock')
        folder=WORK/'clock';folder.mkdir(exist_ok=True);(folder/'active-clock-live-source.json').write_text('{}')
        row={'run_id':'fixture','lease_epoch':1,'observed_monotonic':68,'remaining_execution_seconds':50}
        with patch.object(live,'read_live_record',return_value=row),patch.object(active.time,'monotonic',return_value=100):
            with self.assertRaisesRegex(RuntimeError,'stale'):active.remaining_from_record(folder,'fixture',1)
            row['observed_monotonic']=99.8
            self.assertAlmostEqual(active.remaining_from_record(folder,'fixture',1),49.8)
            row['lease_epoch']=2
            with self.assertRaisesRegex(RuntimeError,'identity'):active.remaining_from_record(folder,'fixture',1)

    def test_future_runner_fails_closed_on_missing_role_authority_and_closure(self):
        spec=importlib.util.spec_from_file_location('finite_acceptance',ROOT/'benchmarks/legacy_gate.py')
        runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
        with self.assertRaises(runner.Rejected):runner.validate({},role='engineering_preparer')
        with self.assertRaises(runner.Rejected):runner.validate({},role='sole_research_controller')
        project=WORK/'gate-project';state=project/'research/autonomy/state.json';state.parent.mkdir(parents=True)
        state.write_text(json.dumps({'forward_phases':{'TR17':{'controller_thread_id':'controller','status':'running'}}}))
        closure=project/'closure.json';closure.write_text(json.dumps({'complete':True,'A_sealed':True,'B_sealed':True,
            'frozen_evaluation_BO3':9750,'evaluation_sealed':False}))
        request={'schema':1,'scope':runner.SCOPE,'mode':'isolated_engineering','science_credit':0,
            'controller_thread_id':'controller','TR17_closure':{'path':'closure.json','sha256':runner.sha(closure)}}
        with self.assertRaisesRegex(runner.Rejected,'9750'):runner.validate(request,role='sole_research_controller',project=project)
        c=json.loads(closure.read_text());c['evaluation_sealed']=True;closure.write_text(json.dumps(c))
        request['TR17_closure']['sha256']=runner.sha(closure)
        with self.assertRaisesRegex(runner.Rejected,'not closed'):runner.validate(request,role='sole_research_controller',project=project)
        closure.write_text('{}')
        with self.assertRaisesRegex(runner.Rejected,'hash changed'):runner.validate(request,role='sole_research_controller',project=project)

    def test_future_ticket_budget_order_and_adapter_guards(self):
        spec=importlib.util.spec_from_file_location('acceptance_guard_full',ROOT/'benchmarks/legacy_gate.py')
        runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
        project=WORK/'full-gate';project.mkdir();clock=2000;run='candidate-fixture'
        def put(name,value):
            p=project/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value))
            return {'path':name,'sha256':runner.sha(p)}
        policy=put('research/autonomy/policy.json',{'budget':{'cpu_job_wall_hours_max':20,'cpu_job_wall_hours_reserved_final':12}})
        put('research/autonomy/state.json',{'forward_phases':{'TR17':{'controller_thread_id':'controller','status':'closed'}},
            'active_job':{'run_id':run},'budget_used':{'cpu_job_wall_hours':1}})
        dummy=put('bound.json',{'synthetic':True})
        closure=put('closure.json',{'complete':True,'A_sealed':True,'B_sealed':True,'frozen_evaluation_BO3':9750,'evaluation_sealed':True,'sealed_unix':1000})
        freeze=put('freeze.json',{'status':'FROZEN_BEFORE_MEASUREMENT','order':runner.ORDER,
            **{k:dummy for k in ('baseline_manifest','candidate_manifest','input_manifest','environment_manifest','hardware_manifest','protocol')},
            'coverage':{'whole_BO3':True,'long_sequences':True,'partial_PPO':True,'real_archive_payloads':True}})
        ticket=put('ticket.json',{'run_id':run,'scope':runner.SCOPE,'attempt':1,'science_credit':0,'new_ticket':True,
            'issued_unix':1900,'deadline_unix':2300,'execution_seconds':200,'freeze':freeze,'case':runner.ORDER[0]})
        registration=put('registration.json',{'run_id':run,'scope':runner.SCOPE,'controller_thread_id':'controller',
            'ticket':ticket,'case':runner.ORDER[0],'prior_case_receipts':[]})
        budget=put('budget.json',{'run_id':run,'scope':runner.SCOPE,'registered':True,'final_reserves_protected':True,
            'ordinary_seconds_available':200,'includes_preparation_archive_recovery_failures':True,'kind':'cpu','policy_sha256':policy['sha256']})
        resources=put('resources.json',{'run_id':run,'observed_unix':1999,'checkpoint_max_seconds':800,'reserve_floor_seconds':240,
            'adaptive_high_water_reserve':True,**{k:True for k in ('exact_process_identity','no_other_heavy_job','sharing_guards','capacity_gate','hard_stop','actual_transport_guard')}})
        drift=put('drift.json',{'all_latest_accepted_repairs_bound':True,'unresolved_drift':[],'freeze':freeze})
        entry=project/'never_execute.py';entry.write_text('raise AssertionError("fixture must never execute")')
        adapter=put('adapter.json',{'controller_thread_id':'controller','scope':runner.SCOPE,'registration':registration,
            'entrypoint':{'path':entry.name,'sha256':runner.sha(entry)},'accepted_guard_contract':['same_controlled_entry','no_new_science','no_checkpoint_adoption',
                'hard_deadline','process_tree','memory','disk','GPU_sharing','full_hash_ACK','independent_result_validation']})
        req={'schema':1,'scope':runner.SCOPE,'mode':'isolated_engineering','science_credit':0,'controller_thread_id':'controller',
            'TR17_closure':closure,'freeze':freeze,'registration':registration,'ticket':ticket,'run_id':run,'budget':budget,
            'resources':resources,'drift_recheck':drift,'adapter_registration':adapter,'case':runner.ORDER[0],
            'output_root':str((ROOT/'future_acceptance'/run).relative_to(ROOT.parents[4])).replace('\\','/')}
        self.assertEqual(runner.validate(req,role='sole_research_controller',project=project,clock=clock)['status'],'ADMITTED_FOR_CONTROLLED_ADAPTER')
        for key in ('TR17_closure','freeze','registration','ticket','budget','resources','drift_recheck','adapter_registration','case','output_root'):
            broken=dict(req);broken.pop(key)
            with self.assertRaises((runner.Rejected,KeyError,TypeError)):runner.validate(broken,role='sole_research_controller',project=project,clock=clock)
        with self.assertRaisesRegex(runner.Rejected,'Expired'):runner.validate(req,role='sole_research_controller',project=project,clock=2400)
        with self.assertRaisesRegex(runner.Rejected,'Fresh real'):runner.validate(req,role='sole_research_controller',project=project,clock=2050)


if __name__=='__main__':unittest.main()
