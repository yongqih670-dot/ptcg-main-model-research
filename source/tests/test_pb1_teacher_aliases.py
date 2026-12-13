import unittest
from ptcg_lab.pb1_data_contract import observed_name_aliases, teacher_components


class TeacherAliases(unittest.TestCase):
    def test_literal_escape_and_unicode_names_form_one_exclusion_component(self):
        groups = [{'episode_id': '1', 'eligible_seats': [0], 'teacher_identity': {
            '0': {'name': r'\u3084\u308b 2nd ver.', 'verified_team_id': 100}}},
            {'episode_id': '2', 'eligible_seats': [1], 'teacher_identity': {'1': {'name': '\u3084\u308b 2nd ver.'}}}]
        labels = teacher_components(groups)
        self.assertEqual(labels[('1', 0)], labels[('2', 1)])
        self.assertEqual(groups[0]['teacher_identity']['0']['name'], r'\u3084\u308b 2nd ver.')

    def test_no_fuzzy_case_punctuation_or_newline_identity_inference(self):
        self.assertEqual(observed_name_aliases(r'A\nB'), [r'A\nB'])
        groups = [{'episode_id': str(i), 'eligible_seats': [0], 'teacher_identity': {'0': {'name': name}}}
                  for i, name in enumerate(['Teacher', 'teacher', 'Teacher!'])]
        self.assertEqual(len(set(teacher_components(groups).values())), 3)


if __name__ == '__main__':
    unittest.main()
