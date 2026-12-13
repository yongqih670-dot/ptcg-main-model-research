"""The PPO-only cold entrypoint must accept PB1 rather than a removed old stage."""
import ast
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from ptcg_lab.io import read_json,atomic_json


class PPOProbeScope(unittest.TestCase):
    def test_real_PB1_scope_reaches_switch_gate_without_GPU_or_optimizer(self):
        root=Path(__file__).resolve().parents[1]
        ticket=read_json(root/'runs/20261110T022303Z_pb1-joint-supervised-005_82dd5b/remote-training-manifest.json')
        # Keep every actual resource/clock/authority field and change only the
        # role/positive diagnostic endpoint to a prospective C engineering cut.
        scope=dict(ticket['TR13_runtime_scope'],learning_role='C',absolute_unique_target=1024)
        class ReachedCorrectAdmission(Exception):pass
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            t={'project_root':'/owned','project_id':'owned','job_directory':'/owned/job',
                'TR13_runtime_scope':scope,'mode':'derived_scientific','new_diagnostic_identity':'PB1'}
            atomic_json(folder/'ticket.json',t)
            atomic_json(folder/'payload-config.json',{'PB1_native_acceptance':True,'PB1_engineering_case':'cut','PB1_arm':'C'})
            with patch('sys.argv',['pb1_gpu_checks','--ticket',str(folder/'ticket.json')]),\
                 patch('ptcg_lab.server_workspace.owned_root',return_value=folder),\
                 patch('ptcg_lab.server_workspace.inside',return_value=folder),\
                 patch('ptcg_lab.pb1_framework.admitted_switches',side_effect=ReachedCorrectAdmission):
                with self.assertRaises(ReachedCorrectAdmission):
                    runpy.run_module('ptcg_lab.pb1_gpu_checks',run_name='__main__')

    def test_only_PPO_main_scope_import_changes_from_executed_supervised_runtime(self):
        root=Path(__file__).resolve().parents[1]
        original=root/'runs/20261110T022303Z_pb1-joint-supervised-005_82dd5b/source/ptcg_lab/pb1_gpu_checks.py'
        before=ast.parse(original.read_text(encoding='utf-8'))
        after=ast.parse((root/'ptcg_lab/pb1_gpu_checks.py').read_text(encoding='utf-8'))
        b={node.name:ast.dump(node,include_attributes=False) for node in before.body if isinstance(node,(ast.FunctionDef,ast.ClassDef))}
        a={node.name:ast.dump(node,include_attributes=False) for node in after.body if isinstance(node,(ast.FunctionDef,ast.ClassDef))}
        self.assertEqual(set(a),set(b))
        self.assertEqual({k for k in a if a[k]!=b[k]},{'main'})
        for node in before.body:
            if isinstance(node,ast.FunctionDef) and node.name=='main':
                for item in ast.walk(node):
                    if isinstance(item,ast.ImportFrom) and item.module=='tr17_scope':item.module='pb1_scope'
        self.assertEqual(ast.dump(before,include_attributes=False),ast.dump(after,include_attributes=False))


if __name__=='__main__':unittest.main()
