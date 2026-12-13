import unittest
from pathlib import Path
from ptcg_lab.io import read_json
from ptcg_lab.pb1_scope import SERVER_PHASE_HARD_BYTES
from ptcg_lab.pb1_framework import capacity_signals


class PhaseCapacitySignals(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        self.profile=read_json(root/'configs/pb1-joint-supervised-gpu-acceptance-002.json')['storage_profile']
        self.capacity={'hard_max_bytes':SERVER_PHASE_HARD_BYTES,'workspace_bytes':SERVER_PHASE_HARD_BYTES-3*2**30,
                       'forecast_growth_bytes':0,'free_bytes':30*2**30}

    def test_real_persistent304_profile_accepts_only_smaller_phase_observation(self):
        result=capacity_signals(self.capacity,self.profile)
        self.assertEqual(result['hard_max_bytes'],SERVER_PHASE_HARD_BYTES)
        self.assertEqual(result['persistent_profile_hard_max_bytes'],304*2**30)
        self.assertFalse(result['workspace_warning'])
        self.assertTrue(result['stricter_phase_limit_preserved'])
        for wrong in (304*2**30,240*2**30,SERVER_PHASE_HARD_BYTES+1):
            with self.subTest(wrong=wrong),self.assertRaises(ValueError):
                capacity_signals({**self.capacity,'hard_max_bytes':wrong},self.profile)

    def test_warning_and_original20GiB_free_reserve_are_preserved(self):
        result=capacity_signals({**self.capacity,'forecast_growth_bytes':2*2**30,'free_bytes':23*2**30},self.profile)
        self.assertTrue(result['workspace_warning'])
        self.assertTrue(result['free_space_warning'])
        self.assertEqual(result['free_reserve_bytes'],20*2**30)


if __name__=='__main__':unittest.main()
