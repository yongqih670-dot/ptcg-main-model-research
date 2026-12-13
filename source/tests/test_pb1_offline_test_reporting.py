from pathlib import Path
import unittest
from unittest.mock import patch
from scripts import pb1_offline_test as test


class OfflineTestReporting(unittest.TestCase):
    def test_whole_source_paired_ratio_preserves_fixed_policy_difference(self):
        rows = []
        for n, base in [(10, 1.0), (100, 4.0), (20, 2.0)]:
            rows.append({'C': {'joint_NLL_sum': base*n, 'nonforced_decisions': n, 'joint_action_correct': .5*n},
                         'D': {'joint_NLL_sum': (base+.25)*n, 'nonforced_decisions': n, 'joint_action_correct': .6*n}})
        result = test.paired_teacher_interval(rows, 2026111015)
        for value in result['D_minus_C_joint_NLL_95CI']:
            self.assertAlmostEqual(value, .25)
        for value in result['D_minus_C_joint_class_accuracy_95CI']:
            self.assertAlmostEqual(value, .1)
        self.assertEqual(result['whole_BO3_replicates'], 20000)

    def test_different_teacher_populations_cannot_be_compared(self):
        row = {'C': {'joint_NLL_sum': 2, 'nonforced_decisions': 1, 'joint_action_correct': 0},
               'D': {'joint_NLL_sum': 4, 'nonforced_decisions': 2, 'joint_action_correct': 1}}
        with self.assertRaisesRegex(ValueError, 'same eligible source'):
            test.paired_teacher_interval([row], 1)

    def test_literal_unicode_alias_is_only_an_observed_name_link(self):
        split = {'all_observed_alias_components': {'known': {'role': 'train', 'names': ['陈明']}}}
        self.assertEqual(test.teacher_category(r'\u9648\u660e', split), 'observed_training_name_component')
        self.assertEqual(test.teacher_category('another account', split), 'no_observed_training_or_validation_name_link')
        self.assertEqual(test.teacher_category('UNKNOWN', split), 'unknown_name')

    def test_unfinished_model_boundary_blocks_before_any_model_or_source_read(self):
        reads = []
        def read(path):
            reads.append(Path(path).name)
            return {'forward_phases': {'PB1': {'offline_test_semantic_inspection_started': False}}}
        with patch.object(test, 'read_json', read), self.assertRaisesRegex(ValueError, 'before any test source'):
            test.verify_models(Path.cwd(), {'PB1_four_fixed_models': {}})
        self.assertEqual(reads, ['state.json'])


if __name__ == '__main__':
    unittest.main()
