import copy
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from ptcg_lab.usage_accounting import MODE,METERS,review,account

class AutomaticUsage(unittest.TestCase):
    def setUp(self):
        self.p=dict(status='active',budget=dict(disk_free_gib_min=20),execution=dict(job_wall_hours_max=2),
                    usage_management=dict(mode=MODE,local_artifact_capacity_gib=472,warn_at={k:1 for k in METERS}))
        self.b={k:12345 for k in (*METERS,'executed_research_experiments')}
    @patch('shutil.disk_usage',return_value=SimpleNamespace(free=25*2**30))
    def test_warnings_are_not_caps(self,_):
        self.assertEqual(list(METERS),review(self.p,self.b,seconds=3600,workspace='.',extra_bytes=4*2**30))
    @patch('shutil.disk_usage',return_value=SimpleNamespace(free=21*2**30))
    def test_safety_preserved(self,_):
        for kwargs,exc in [({'extra_bytes':2*2**30},OSError),({'paid':True},PermissionError),({'final_pool':True},PermissionError),({'seconds':7201},ValueError)]:
            with self.assertRaises(exc):review(self.p,self.b,**dict({'seconds':5,'workspace':'.'},**kwargs))
    def test_nonreset(self):
        old=copy.deepcopy(self.b);b=account(self.b,cpu=3600,jobs=1)
        self.assertEqual(old,self.b)
        self.assertEqual(b['executed_research_experiments'],12346)
        self.assertEqual(b['cpu_job_wall_hours'],12346)
        with self.assertRaises(ValueError):account(b,gpu=-5)
