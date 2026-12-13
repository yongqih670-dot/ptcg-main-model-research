import unittest
from parallel_budget import ParallelBudget


def bank(**overrides):
    limits = dict(project_gpu=100,project_cpu=80,phase_gpu=90,phase_cpu=70,phase_combined=120)
    limits.update(overrides)
    return ParallelBudget(limits,{'gpu':10,'cpu':5},{'gpu':4,'cpu':2})


class ParallelBudgetTests(unittest.TestCase):
    def test_one_slot_per_host_and_independent_identity(self):
        b=bank();b.reserve('remote','server','gpu',30,30,{'invocation':'remote'})
        b.reserve('local','local','gpu',20,20,{'pid':7,'created':10})
        with self.assertRaisesRegex(RuntimeError,'unresolved job'):
            b.reserve('local2','local','gpu',1,1,{'pid':8})
        self.assertEqual(b.totals(True)['project_gpu'],60)

    def test_simultaneous_gpu_cost_is_sum_not_elapsed_max(self):
        b=bank();b.reserve('a','server','gpu',30,30,{'i':1});b.reserve('b','local','gpu',20,20,{'i':2})
        b.observe('a',10,10);b.observe('b',10,10)
        self.assertEqual(b.totals()['project_gpu'],30)
        self.assertEqual(b.totals()['phase_gpu'],24)

    def test_final_reserve_and_phase_combined_are_checked_at_admission(self):
        b=bank(project_gpu=40);b.reserve('a','server','gpu',25,25,{'i':1})
        with self.assertRaisesRegex(RuntimeError,'project_gpu'):
            b.reserve('b','local','gpu',10,10,{'i':2})
        self.assertNotIn('b',b.leases)
        b=bank(phase_combined=35);b.reserve('a','server','gpu',20,20,{'i':1})
        with self.assertRaisesRegex(RuntimeError,'phase_combined'):
            b.reserve('b','local','cpu',15,15,{'i':2})

    def test_only_verified_terminal_identity_releases_unused_reservation(self):
        b=bank();b.reserve('a','server','gpu',30,30,{'i':1});b.observe('a',7,7)
        with self.assertRaises(RuntimeError):b.finish('a',{'i':2},True)
        with self.assertRaises(RuntimeError):b.finish('a',{'i':1},False)
        b.finish('a',{'i':1},True)
        self.assertEqual(b.totals(True)['project_gpu'],17)
        with self.assertRaises(RuntimeError):b.observe('a',8,8)

    def test_wait_credit_requires_exact_gross_net_balance_and_never_local(self):
        b=bank();b.reserve('a','server','gpu',20,100,{'i':1});b.observe('a',50,10,40)
        with self.assertRaises(ValueError):b.observe('a',55,10,44)
        with self.assertRaises(ValueError):b.observe('a',101,20,81)
        with self.assertRaises(ValueError):b.observe('a',51,9,42)
        b.reserve('b','local','gpu',20,30,{'i':2})
        with self.assertRaises(ValueError):b.observe('b',10,5,5)

    def test_nonfinite_and_limit_overruns_fail(self):
        b=bank()
        with self.assertRaises(ValueError):b.reserve('a','local','gpu',float('nan'),100,{'i':1})
        b.reserve('b','local','gpu',20,20,{'i':2})
        with self.assertRaises(ValueError):b.observe('b',21,21)

    def test_adopt_live_server_charge_exactly_once(self):
        policy={'budget':{'gpu_job_wall_hours_max':10,'gpu_job_wall_hours_reserved_final':2,
                          'cpu_job_wall_hours_max':10,'cpu_job_wall_hours_reserved_final':2}}
        state={'budget_used':{'gpu_job_wall_hours':3,'cpu_job_wall_hours':1},
               'forward_phases':{'TR12':{'baseline_budget_used':{'gpu_job_wall_hours':1,'cpu_job_wall_hours':.5},
                                        'GPU_hours_max':5,'CPU_hours_max':5,'combined_hours_max':7}},
               'active_job':{'run_id':'a','compute_kind':'gpu','limit_seconds':7200,
                             'accounted_seconds':3600,'gross_wall_seconds':4000,
                             'verified_shared_wait_seconds':400,'wall_ceiling_seconds':86400},
               'remote_job':{'run_id':'a','identity':{'invocation':'exact'}}}
        b=ParallelBudget.from_project_snapshot(policy,state)
        self.assertEqual(b.totals()['project_gpu'],3*3600)
        self.assertEqual(b.totals()['phase_gpu'],2*3600)
        self.assertEqual(b.totals(True)['project_gpu'],4*3600)
        b.reserve('b','local','gpu',600,600,{'pid':8})
        self.assertEqual(b.totals(True)['project_gpu'],4*3600+600)


if __name__=='__main__':unittest.main()
