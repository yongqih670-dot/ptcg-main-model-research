"""Installed helper identity and same-invocation reconnect read-only admission."""
import ast
import inspect
from types import SimpleNamespace
import unittest
from ptcg_lab import pb1_server,pb1_server_worker,pb1_server_agent,pb1_prepare
from scripts import pb1_mixed_input_cache_candidate as candidate


class InstalledCache(unittest.TestCase):
    def test_installed_materializer_and_upload_filter_match_the_actual_file_tests(self):
        for module,name in [(pb1_server_worker,'materialize_PB1_cached_inputs'),
                            (pb1_server,'missing_cached_input_uploads'),
                            (pb1_prepare,'PB1_completion_reserve_seconds')]:
            function=getattr(module,name,None)
            self.assertIsNotNone(function,'The forward candidate is not installed')
            self.assertEqual(ast.dump(ast.parse(inspect.getsource(function)),include_attributes=False),
                             ast.dump(ast.parse(inspect.getsource(getattr(candidate,name))),include_attributes=False))

    def test_live_reconnect_allows_existing_clock_read_but_never_initialization(self):
        parsed=ast.parse(inspect.getsource(pb1_server_agent))
        tests=[n.test for n in ast.walk(parsed) if isinstance(n,ast.If)
               and 'reattached_live' in ast.unparse(n.test) and 'op not in' in ast.unparse(n.test)]
        self.assertEqual(len(tests),1)
        code=compile(ast.Expression(tests[0]),'<actual RPC admission>','eval')
        agent=SimpleNamespace(reattached_live=True)
        for operation in ['status','clock_status','archive_chunk','archive_ack','read_file']:
            self.assertFalse(eval(code,{'agent':agent,'op':operation}))
        for operation in ['initialize','start','begin','chunk','commit']:
            self.assertTrue(eval(code,{'agent':agent,'op':operation}))


if __name__=='__main__':unittest.main()
