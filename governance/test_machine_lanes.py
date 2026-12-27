import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from ptcg_lab.machine_lanes import ALLOWED_ROLES, ROLES, VERSION, VERSION_V1, finish, start
from ptcg_lab.usage_accounting import METERS
from ptcg_lab.fast_evaluation import worker_limit, same_order, configure_worker
from ptcg_lab.sprint_schedule import candidate_schedule


class Lanes(unittest.TestCase):
    def setUp(self):
        self.s = dict(controller_thread_id="owner", budget_used=dict.fromkeys(METERS, 0))
        self.s["budget_used"]["executed_research_experiments"] = 0
        self.p = dict(status="active", budget=dict(disk_free_gib_min=20),
                      usage_management=dict(mode="automatic_usage_v1", warn_at=dict.fromkeys(METERS, 100)),
                      execution=dict(max_concurrent_heavy_jobs=2, cpu_workers_max=12, job_wall_hours_max=2,
                                     machine_overlap=dict(mode=VERSION_V1, roles=ROLES, max_per_machine=1)))
        self.t = dict(owner="owner", seconds=60, deadline=150, authority="d"*64,
                      protocol="c"*64, workspace_bytes=1 << 30)
        self.a = dict(self.t, machine="server", run_id="T1", role="training", host_preflight=True)
        self.b = dict(self.t, machine="local", run_id="E1", role="evaluation", workers=12,
                      sealed_input="a"*64, source_run="prior")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        disk = patch("ptcg_lab.usage_accounting.shutil.disk_usage", return_value=SimpleNamespace(free=30 << 30))
        self.disk = disk.start()
        self.addCleanup(disk.stop)

    def add(self, ticket, user="owner", auth=True):
        self.s = start(self.s, self.p, user, ticket, workspace=self.tmp.name, now=100,
                       check_authority=lambda t: auth, check_stop=lambda: None)

    def close(self, ticket, passed=True, **extra):
        r = dict(machine=ticket["machine"], run_id=ticket["run_id"], protocol=ticket["protocol"],
                 proof="b"*64, cpu=1., gpu=2. if ticket is self.a else 0., download=3, artifact=4,
                 status="complete", children_exited=True, empty_cgroup=True)
        self.s = finish(self.s, "owner", {**r, **extra}, verify_terminal=lambda *_: passed)

    def test_independent_success_and_failure(self):
        self.add(self.a);self.add(self.b)
        self.close(self.b, status="failed")
        self.assertEqual(self.s["active_run_id"], "T1")
        self.close(self.a)
        self.assertIsNone(self.s["active_job"])
        self.assertEqual(self.s["budget_used"]["executed_research_experiments"], 2)
        self.assertAlmostEqual(self.s["budget_used"]["cpu_job_wall_hours"], 2/3600)
        self.assertAlmostEqual(self.s["budget_used"]["gpu_job_wall_hours"], 2/3600)
        self.assertEqual(self.s["budget_used"]["new_workspace_artifacts_gib"], 8/2**30)
        with self.assertRaises(ValueError): self.add(self.b)

    def test_other_order(self):
        self.add(self.b);self.add(self.a)
        self.close(self.a);self.close(self.b)
        self.assertEqual(len(self.s["machine_receipts"]), 2)

    def test_no_double_booking(self):
        self.add(self.a)
        for t in (dict(self.a, run_id="T2"),dict(self.b, source_run="T1"),dict(self.b, run_id="T1")):
            with self.assertRaises(ValueError): self.add(t)
        self.add(self.b)
        with self.assertRaises(ValueError): self.add(dict(self.b, run_id="E2"))

    def test_scope(self):
        for t in (dict(self.b, workers=13),dict(self.b, paid=True),dict(self.a, host_preflight=False),
                  dict(self.a, role="evaluation"),dict(self.a, seconds=7201),dict(self.b, deadline=99),
                  dict(self.b, sealed_input=None),dict(self.a, final_pool=True)):
            with self.assertRaises(ValueError): self.add(t)
        with self.assertRaises(ValueError): self.add(self.a, user="other")
        with self.assertRaises(ValueError): self.add(self.a, auth=False)
        self.s["active_job"] = {"run_id":"occupied"}
        with self.assertRaises(ValueError): self.add(self.b)

    def test_missing_terminal_holds_lane(self):
        self.add(self.a)
        with self.assertRaises(ValueError): self.close(self.a, False)
        with self.assertRaises(ValueError): self.close(self.a, empty_cgroup=False)
        with self.assertRaises(ValueError): self.close(self.a, artifact=-1)
        self.assertEqual(self.s["active_run_id"], "T1")

    def test_combined_disk_reserve(self):
        self.add(self.a)
        self.disk.return_value = SimpleNamespace(free=(21 << 30)+1)
        with self.assertRaises(OSError): self.add(self.b)

    def test_slots(self):
        tasks = [dict(id=i,opponent=i%3,seed=7+2*i)for i in range(22)]
        out = same_order(tasks,[0,1,2])
        self.assertEqual(sorted(out,key=lambda t:t["id"]),tasks)
        with self.assertRaises(ValueError): same_order(tasks+tasks[:1],[0,1,2])
        self.assertEqual(worker_limit(19<<30,12,resident=11),12)
        self.assertLess(worker_limit(2<<30,12,resident=8),8)
        self.assertLessEqual(worker_limit(16<<30,12),6)

    def test_fast_replay(self):
        import gzip, io
        obj = dict(foo=[3.5,False,None,"实战",{"⚡":"a\nb"}])
        evaluator = SimpleNamespace()
        configure_worker(evaluator)
        target = io.BytesIO()
        with evaluator.gzip.open(target,"wt",encoding="utf-8",compresslevel=6) as out:
            evaluator.json.dump(obj,out,ensure_ascii=False,separators=(",",":"))
        self.assertEqual(gzip.decompress(target.getvalue()),json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode())

    def test_screen_never_reused(self):
        plan=candidate_schedule()
        ids=[i for v in plan.values()for c in v["cells"]for i in range(c["first"],c["stop"])]
        self.assertEqual(ids, list(range(2900)))
        self.assertEqual(plan["screen"]["series_each"],500)
        self.assertTrue(all(c["first"]%2==0 for v in plan.values()for c in v["cells"]))


class LanesV2LocalGPU(unittest.TestCase):
    def setUp(self):
        self.s = dict(controller_thread_id="owner", budget_used=dict.fromkeys(METERS, 0))
        self.s["budget_used"]["executed_research_experiments"] = 0
        self.p = dict(
            status="active",
            budget=dict(disk_free_gib_min=20),
            usage_management=dict(mode="automatic_usage_v1", warn_at=dict.fromkeys(METERS, 100)),
            execution=dict(
                max_concurrent_heavy_jobs=2,
                cpu_workers_max=12,
                job_wall_hours_max=2,
                machine_overlap=dict(
                    mode=VERSION,
                    roles=ROLES,
                    allowed_roles={k: list(v) for k, v in ALLOWED_ROLES.items()},
                    max_per_machine=1,
                    local_gpu=dict(max_vram_mib=8192, pause_temp_c=85),
                ),
            ),
        )
        self.base = dict(
            owner="owner",
            seconds=600,
            deadline=700,
            authority="d" * 64,
            protocol="c" * 64,
            workspace_bytes=1 << 30,
        )
        self.server_train = dict(
            self.base, machine="server", run_id="S1", role="training", host_preflight=True, cohort_id="COHORT_S"
        )
        self.local_train = dict(
            self.base,
            machine="local",
            run_id="L1",
            role="training",
            local_gpu_preflight=True,
            workers=8,
            max_vram_mib=8192,
            pause_temp_c=85,
            cohort_id="COHORT_L",
        )
        self.local_eval = dict(
            self.base,
            machine="local",
            run_id="E1",
            role="evaluation",
            workers=12,
            sealed_input="a" * 64,
            source_run="prior",
        )
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        disk = patch("ptcg_lab.usage_accounting.shutil.disk_usage", return_value=SimpleNamespace(free=40 << 30))
        disk.start()
        self.addCleanup(disk.stop)

    def add(self, ticket):
        self.s = start(
            self.s,
            self.p,
            "owner",
            ticket,
            workspace=self.tmp.name,
            now=100,
            check_authority=lambda _: True,
            check_stop=lambda: None,
        )

    def close(self, ticket, gpu=15.0, **extra):
        r = dict(
            machine=ticket["machine"],
            run_id=ticket["run_id"],
            protocol=ticket["protocol"],
            proof="b" * 64,
            cpu=4.0,
            gpu=gpu,
            download=0,
            artifact=128,
            status="complete",
            children_exited=True,
            empty_cgroup=True,
            gpu_guard=dict(samples=12, peak_temp_c=50.0, peak_torch_allocated_mib=148.8),
        )
        self.s = finish(self.s, "owner", {**r, **extra}, verify_terminal=lambda *_: True)

    def test_parallel_local_gpu_and_server_distinct_cohorts(self):
        self.add(self.local_train)
        self.add(self.server_train)
        self.assertEqual(self.s["active_run_id"], "L1+S1")
        with self.assertRaises(ValueError):
            self.add(self.local_eval)
        self.close(self.local_train, gpu=30.0)
        self.assertEqual(self.s["active_run_id"], "S1")
        self.add(self.local_eval)
        self.close(self.local_eval, gpu=0.0)
        self.close(self.server_train, gpu=45.0)
        self.assertIsNone(self.s["active_job"])
        self.assertAlmostEqual(self.s["budget_used"]["gpu_job_wall_hours"], 75.0 / 3600.0)

    def test_forbid_splitting_same_cohort_across_machines(self):
        self.add(self.local_train)
        with self.assertRaises(ValueError):
            self.add(dict(self.server_train, cohort_id="COHORT_L"))

    def test_local_gpu_guard_limits_enforced(self):
        for bad in (
            dict(self.local_train, local_gpu_preflight=False),
            dict(self.local_train, max_vram_mib=8193),
            dict(self.local_train, pause_temp_c=86),
            dict(self.local_train, workers=13),
        ):
            with self.assertRaises(ValueError):
                self.add(bad)
        self.add(self.local_train)
        with self.assertRaises(ValueError):
            self.close(self.local_train, gpu_guard={})
        with self.assertRaises(ValueError):
            self.close(self.local_train, children_exited=False)
