import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ptcg_lab.io import atomic_json
from ptcg_lab.processes import KillOnCloseJob
from scripts.run_experiment import allowed_seconds, verify_snapshot


class SupervisorTests(unittest.TestCase):
    def test_final_budget_reserve_cannot_be_spent_by_development(self):
        policy={'budget':{'cpu_job_wall_hours_max':60,'cpu_job_wall_hours_reserved_final':12},
                'execution':{'job_wall_hours_max':2}}
        state={'budget_used':{'cpu_job_wall_hours':48}}
        self.assertEqual(allowed_seconds(policy,state,False,120),0)
        self.assertEqual(allowed_seconds(policy,state,True,120),120)
        state['budget_used']['cpu_job_wall_hours']=60
        self.assertEqual(allowed_seconds(policy,state,True,120),0)

    def test_tampered_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'source').mkdir()
            (root/'source/main.py').write_text('tampered=True\n')
            atomic_json(root/'source-manifest.json',{'main.py':'wrong-hash'})
            with self.assertRaisesRegex(RuntimeError,'snapshot changed'):
                verify_snapshot(root)

    @unittest.skipUnless(os.name=='nt','Windows supervisor lifetime contract')
    def test_job_close_terminates_sleeping_child(self):
        job=KillOnCloseJob()
        child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'])
        try:
            job.assign(child.pid)
            self.assertIsNone(child.poll())
            job.close()
            child.wait(timeout=3)
            self.assertIsNotNone(child.poll())
        finally:
            job.close()
            if child.poll() is None:
                child.kill(); child.wait(timeout=3)


if __name__=='__main__':
    unittest.main()
