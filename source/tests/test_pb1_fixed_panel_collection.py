"""The exact fixed-panel terminal selector must retain every actual proof."""
from pathlib import Path
import ast,copy,inspect,unittest
from ptcg_lab.io import read_json
from scripts.pb1_fixed_panel_collection_candidate import skip_PB1_inapplicable_selfplay_report as skip

class FixedPanelCollection(unittest.TestCase):
    def setUp(self):
        self.root=Path(__file__).resolve().parents[1]
        self.run=self.root/'runs/20261110T063350Z_pb1-C-native-PPO-002_2d1e3a'
        self.manifest=read_json(self.run/'remote-training-manifest.json')

    def test_actual_finished_fixed_panel_omits_only_the_inapplicable_selfplay_name(self):
        self.assertFalse((self.run/'remote-results/PB1-selfplay-snapshot-audit.json').exists())
        self.assertTrue(read_json(self.run/'ACTUAL_NATIVE_PPO_ACCEPTANCE.json')['complete'])
        self.assertTrue(skip(self.manifest,'PB1-selfplay-snapshot-audit.json'))
        for name in ['recovery-v2.json','framework-v2-cold-recovery.json','PB1-real-input-parity.json',
                     'PB1-real-full-BPTT.json','PB1-cold-next-step-comparison.json','complete-inherited-state-restore.json']:
            self.assertTrue((self.run/'remote-results'/name).is_file())
            self.assertFalse(skip(self.manifest,name))

    def test_unknown_phase_or_learning_opponents_cannot_use_this_selector(self):
        for mutate in ('phase','weight','panel'):
            m=copy.deepcopy(self.manifest)
            if mutate=='phase':m['new_diagnostic_identity']='NT1'
            elif mutate=='weight':m['training_config']['league']['weights']['historical_learner']=.1
            else:m['training_config']['league']['fixed_opponents']=m['training_config']['league']['fixed_opponents'][:1]
            with self.assertRaises(ValueError):skip(m,'PB1-selfplay-snapshot-audit.json')

    def test_installed_complete_module_diff_is_only_the_terminal_report_selector(self):
        from ptcg_lab import pb1_server
        actual=ast.parse(inspect.getsource(pb1_server))
        baseline=ast.parse((self.run/'source/ptcg_lab/pb1_server.py').read_text(encoding='utf-8'))
        helpers=[n for n in actual.body if isinstance(n,ast.FunctionDef) and n.name=='skip_PB1_inapplicable_selfplay_report']
        self.assertEqual(len(helpers),1)
        self.assertEqual(ast.dump(helpers[0],include_attributes=False),ast.dump(ast.parse(inspect.getsource(skip)).body[0],include_attributes=False))
        actual.body.remove(helpers[0]);count=0
        for node in ast.walk(actual):
            for field,value in ast.iter_fields(node):
                if isinstance(value,list):
                    kept=[]
                    for item in value:
                        if isinstance(item,ast.If) and ast.unparse(item.test)=='skip_PB1_inapplicable_selfplay_report(manifest, name)':
                            self.assertEqual(len(item.body),1);self.assertIsInstance(item.body[0],ast.Continue);count+=1
                        else:kept.append(item)
                    setattr(node,field,kept)
        self.assertEqual(count,1)
        self.assertEqual(ast.dump(actual,include_attributes=False),ast.dump(baseline,include_attributes=False))

if __name__=='__main__':unittest.main()
