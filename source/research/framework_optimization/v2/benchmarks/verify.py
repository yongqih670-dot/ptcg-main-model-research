"""Local acceptance only. Does not invoke runner, SSH, or scientific jobs."""
from pathlib import Path
import contextlib,hashlib,io,json,sys,time,unittest,importlib.util
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source'),str(V2/'tests')]

def main():
    began=time.monotonic();manifest=json.loads((V2/'baseline/manifest.json').read_text(encoding='utf-8'))
    for group in ('baseline','prior_candidate','protected'):
        for name,ref in manifest[group].items():
            expected=ref['sha256'] if isinstance(ref,dict) else ref
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:raise ValueError('Read-only source drift: '+name)
    loader=unittest.TestLoader();suite=loader.discover(str(V2/'tests'),pattern='test_*.py')
    sys.path[:0]=[str(V2.parent/'source'),str(V2.parent/'benchmarks')]
    spec=importlib.util.spec_from_file_location('v1_candidate_tests',V2.parent/'tests/test_candidates.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);suite.addTests(loader.loadTestsFromModule(module))
    # Its derivative test writes one report via WORK; keep that output in v2.
    # Source/import paths were already bound to the read-only v1 candidate.
    module.WORK=V2
    for module in ('tests.test_ppo_accounting','tests.test_training_checkpoint','tests.test_checkpoint_refs','tests.test_archive_outbox','tests.test_systemd_job'):
        suite.addTests(loader.loadTestsFromName(module))
    output=io.StringIO();result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    (V2/'reports/acceptance-tests.txt').write_text(output.getvalue(),encoding='utf-8')
    report=dict(passed=result.wasSuccessful(),tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),seconds=time.monotonic()-began,
        reused_production_tests=True,scientific_decision_credit=0,production_activation=False)
    (V2/'reports/acceptance-tests.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
    if not result.wasSuccessful():print(output.getvalue());raise SystemExit(1)
if __name__=='__main__':main()
