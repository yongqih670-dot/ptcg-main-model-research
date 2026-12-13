"""Preserve exact clock identity and terminal race protections without tree scans."""
from pathlib import Path
from types import SimpleNamespace
import copy
import tempfile
import unittest
from unittest.mock import Mock,patch
import ast
import inspect
from ptcg_lab.io import read_json,atomic_json
from ptcg_lab.systemd_job import identity
from scripts.pb1_light_clock_candidate import clock_status_without_capacity


class LightClock(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.job=Path(self.tmp.name).resolve()
        manifest=read_json(root/'runs/20261110T031502Z_pb1-opponent-bc-science-001_b36808/remote-training-manifest.json')
        self.ticket={k:copy.deepcopy(manifest[k]) for k in ('TR13_runtime_scope','mode','new_diagnostic_identity')}
        self.ticket.update(job_directory=str(self.job),unit='ptcg-owned.service',run_id='owned-PB1-source',lease_epoch=142)
        self.props={'unit':self.ticket['unit'],'LoadState':'loaded','ActiveState':'active','SubState':'running',
                    'InvocationID':'1'*32,'ExecMainStartTimestampMonotonic':'123','ControlGroup':'/owned'}
        self.agent=SimpleNamespace(ticket=self.ticket,job=self.job,started=True,handle=identity(self.props,'boot'),
                                   systemd=SimpleNamespace(inspect_service=Mock(return_value=self.props)),admit=Mock(side_effect=AssertionError('No capacity scan')))
        self.record={'run_id':self.ticket['run_id'],'lease_epoch':142,'verified_wait_seconds':0.0}
        original=Path.read_text
        def read(path,*args,**kwargs):
            return 'boot' if str(path).replace('\\','/')=='/proc/sys/kernel/random/boot_id' else original(path,*args,**kwargs)
        self.patcher=patch.object(Path,'read_text',read);self.patcher.start();self.addCleanup(self.patcher.stop)

    def test_live_read_has_same_exact_identity_and_no_capacity_scan(self):
        with patch('ptcg_lab.pb1_live_clock.read_live_record',return_value=self.record) as read:
            result=clock_status_without_capacity(self.agent)
        self.assertEqual(result['identity'],self.agent.handle)
        self.assertEqual(result['active-clock-server.json'],self.record)
        read.assert_called_once_with(self.job,self.ticket['run_id'],142)
        self.agent.admit.assert_not_called()
        self.assertNotIn('capacity',result)

    def test_foreign_invocation_and_foreign_record_rejected(self):
        self.agent.systemd.inspect_service.return_value={**self.props,'InvocationID':'2'*32}
        with self.assertRaisesRegex(ValueError,'invocation'):
            clock_status_without_capacity(self.agent)
        self.agent.systemd.inspect_service.return_value=self.props
        with patch('ptcg_lab.pb1_live_clock.read_live_record',return_value={**self.record,'lease_epoch':141}):
            with self.assertRaisesRegex(ValueError,'Foreign'):
                clock_status_without_capacity(self.agent)

    def test_missing_producer_requires_terminal_empty_same_invocation(self):
        ended={**self.props,'ActiveState':'inactive','SubState':'dead','ControlGroup':''}
        atomic_json(self.job/'active-clock-server.json',self.record)
        self.agent.systemd.inspect_service.side_effect=[self.props,ended]
        with patch('ptcg_lab.pb1_live_clock.read_live_record',side_effect=FileNotFoundError):
            result=clock_status_without_capacity(self.agent)
        self.assertTrue(result['terminal'])
        self.assertEqual(result['active-clock-server.json'],self.record)
        for invalid in [self.props,{**ended,'ControlGroup':'/still-owned'},{**ended,'InvocationID':'2'*32}]:
            self.agent.systemd.inspect_service.side_effect=[self.props,invalid]
            with patch('ptcg_lab.pb1_live_clock.read_live_record',side_effect=FileNotFoundError):
                with self.assertRaises(ValueError):
                    clock_status_without_capacity(self.agent)

    def test_unstarted_or_out_of_scope_cannot_read(self):
        self.agent.started=False
        with self.assertRaisesRegex(ValueError,'initialize'):
            clock_status_without_capacity(self.agent)
        self.agent.started=True
        self.ticket['new_diagnostic_identity']='TR17'
        with self.assertRaises(ValueError):
            clock_status_without_capacity(self.agent)

    def test_installed_helper_is_the_exact_tested_AST_when_activated(self):
        from ptcg_lab import pb1_server_agent
        installed=getattr(pb1_server_agent,'clock_status_without_capacity',None)
        if installed is None:
            self.skipTest('The active original runtime is deliberately unchanged')
        self.assertEqual(ast.dump(ast.parse(inspect.getsource(installed)),include_attributes=False),
                         ast.dump(ast.parse(inspect.getsource(clock_status_without_capacity)),include_attributes=False))


if __name__=='__main__':unittest.main()
