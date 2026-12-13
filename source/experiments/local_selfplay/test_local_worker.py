import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from run_local_job import inside,kernel_limits,validate_ticket


class LocalWorkerTests(unittest.TestCase):
    def test_output_escape_rejected(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            root=Path(directory).resolve()
            self.assertEqual(inside(root,root/'own.pt'),root/'own.pt')
            with self.assertRaises(ValueError):inside(root,root/'../another/model.pt')
            with self.assertRaises(ValueError):inside(root,root.parent/'somebody/model.pt')

    def test_current_unactivated_project_cannot_issue_itself_training_permission(self):
        root=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(dir=root) as directory:
            ticket=Path(directory)/'ticket.json';ticket.write_text('{}',encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'has not been activated'):
                validate_ticket(ticket)

    @unittest.skipUnless(os.name=='nt','Windows-only actual job protection')
    def test_actual_kernel_caps_allocation_failure_and_owned_child_termination(self):
        import psutil
        source=Path(__file__).resolve().parents[2]/'ptcg_lab/processes.py'
        # parents[2] is project root for experiments/local_selfplay/test.py.
        spec=importlib.util.spec_from_file_location('owned_job_test',source)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        job=module.KillOnCloseJob();child=None
        try:
            cpus=psutil.Process().cpu_affinity()[:2]
            actual=kernel_limits(job,cpus,64*2**20)
            self.assertEqual(actual['memory_max_bytes'],64*2**20)
            code='import sys,time,json;sys.stdin.read(1)\ntry:\n x=bytearray(96*2**20);print("unexpected-allocation",flush=True)\nexcept MemoryError:\n print("memory-limit-enforced",flush=True)\ntime.sleep(60)'
            child=subprocess.Popen([sys.executable,'-B','-S','-c',code],stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            job.assign(child.pid)
            self.assertEqual(set(psutil.Process(child.pid).cpu_affinity()),set(cpus))
            child.stdin.write('x');child.stdin.close()
            self.assertEqual(child.stdout.readline().strip(),'memory-limit-enforced')
            self.assertIsNone(child.poll())
            job.close();child.wait(timeout=5)
            self.assertIsNotNone(child.poll())
        finally:
            job.close()
            if child and child.poll() is None:child.kill();child.wait(timeout=5)
            if child:
                for stream in (child.stdin,child.stdout,child.stderr):
                    if stream and not stream.closed:stream.close()


if __name__=='__main__':unittest.main()
