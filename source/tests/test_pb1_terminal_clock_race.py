import copy
from pathlib import Path
import runpy
import unittest
from ptcg_lab.io import read_json
from ptcg_lab.pb1_server_agent import terminal_status_after_clock_exit


class TerminalClockRace(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        self.final=read_json(root/'runs/20261109T213406Z_pb1-joint-supervised-004_d29451/server-final-observation.json')
        self.running=copy.deepcopy(self.final)
        self.running['service_properties'].update(ActiveState='active',SubState='running',ControlGroup='/owned-active',
                                                  ExecMainExitTimestampMonotonic='0')

    def test_actual_same_invocation_exit_can_use_terminal_durable_clock(self):
        self.assertEqual(terminal_status_after_clock_exit(self.running,lambda:self.final),self.final)

    def test_stdlib_bootstrap_execution_context_has_no_relative_import_dependency(self):
        root=Path(__file__).resolve().parents[1]
        bootstrap=runpy.run_path(str(root/'ptcg_lab/pb1_server_agent.py'),run_name='ptcg_trial_bootstrap')
        result=bootstrap['terminal_status_after_clock_exit'](self.running,lambda:self.final)
        self.assertEqual(result['identity'],self.final['identity'])

    def test_no_terminal_or_reused_invocation_or_nonempty_group_is_rejected(self):
        for fields in ({'ActiveState':'active','SubState':'running'},
                       {'InvocationID':'0'*32},{'ControlGroup':'/still-owned'}):
            bad=copy.deepcopy(self.final)
            bad['service_properties'].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                terminal_status_after_clock_exit(self.running,lambda:bad)


if __name__=='__main__':unittest.main()
