"""Causal regression and real terminal-event transport failure, no network/GPU."""
import ast, hashlib, json, pathlib, subprocess, sys, time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
OLD=ROOT.parent/'v8_20261108_idle_GPU4'
from performance import read,sha,save_new,PROJECT
from archive_alignment import CompletionReserve
from candidate.ptcg_lab.tr17_checkpoint_reserve import CheckpointReserve
from candidate.ptcg_lab.framework_v2_checkpoint_cadence import Cadence

def main():
    began=time.monotonic();checks=[]
    # The exact observed sufficient cause must still reject new computation.
    full=CompletionReserve();full.observe(575.);durable=CheckpointReserve()
    c=Cadence(maximum_gap=800,commit_reserve=240)
    assert c.decision(30,full.estimate(durable.estimate(0,0,False)))=='operation_exceeds_safe_window'
    assert c.decision(30,durable.estimate(0,0,False))!='operation_exceeds_safe_window'
    checks.append('Actual failed-source whole-transaction reserve reproduces old rejection; new-computation gate retained')
    durable.observe(400.)
    assert c.decision(30,durable.estimate(0,0,False))=='operation_exceeds_safe_window'
    checks.append('Actually excessive individual durable reserve still fails800; no reserve clamp')
    # Same candidate function AST runs inside the actual forthcoming CPU cut.
    main_ast=next(n for n in ast.parse((ROOT/'full_worker.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='main')
    run_ast=next(n for n in ast.parse((ROOT/'cpu_archive_tail_impl.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='run')
    names=['recovery_reserve','mark_reliable','publish','archive_keepalive','save']
    for name in names:
        a=next(n for n in main_ast.body if isinstance(n,ast.FunctionDef) and n.name==name)
        b=next(n for n in run_ast.body if isinstance(n,ast.FunctionDef) and n.name==name)
        assert ast.dump(a)==ast.dump(b)
    checks.append('All five actual candidate archive-control functions are AST exact in the CPU fixture')
    # Every inherited execution/input module remains byte exact on both arms.
    counts={}
    for arm in ['baseline','candidate']:
        count=0
        for path in (OLD/arm).rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts:
                assert path.read_bytes()==(ROOT/arm/path.relative_to(OLD/arm)).read_bytes();count+=1
        counts[arm]=count
    checks.append('Both complete inherited implementation/input trees are byte exact')
    # A real local child ends while archive_pending is in flight. Preserve
    # the native report/cause, and never issue a replacement transfer/job.
    native={'returncode':1,'stderr':'ORIGINAL_NATIVE_RESERVE_FAILURE','terminal':{'MainPID':'0','ControlGroup':''}}
    child="import json,sys\nsys.stdin.readline()\nprint(json.dumps({'event':'archive_begin','run_id':'CPU-native-terminal','epoch':1}),flush=True)\nsys.stdin.readline()\nprint(json.dumps({'event':'final','report':"+repr(native)+"}),flush=True)\n"
    from archive_controller import exchange
    out=ROOT/'reports/terminal-event-fault';out.mkdir()
    try:exchange([sys.executable,'-B','-c',child],{'worker':'archive_tail_worker.py','case':'CPU-native-terminal','wire_fixture_no_cache':True},out,PROJECT,20)
    except RuntimeError as e:
        assert 'ORIGINAL_NATIVE_RESERVE_FAILURE' in str(e) and 'returncode=1' in str(e)
    else:raise AssertionError('Terminal failure masked or accepted')
    assert read(out/'terminal-report.json')==native and read(out/'terminal-event.json')['report']==native
    checks.append('Actual subprocess terminal event preserves native failure during archive RPC; no retry')
    gpu=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','--kind','GPU'],capture_output=True,text=True,timeout=20)
    assert gpu.returncode and 'No new GPU scope' in gpu.stderr and not (PROJECT/'research/autonomy/job.lock').exists()
    checks.append('Unapproved GPU rejected before registration or job lock')
    # Confirm every required original file exists in the fully archived census.
    summary=read(OLD/'reports/job-framework-v8-20261108T051030Z-421aeebaf0/stdout.json')['summary']
    from archive_index import existing_sources
    from ptcg_lab.archive_compressed import verify_archive
    index=existing_sources();ref=summary['catalog_reference'];s=index[ref['sha256']]
    catalog=json.loads(verify_archive(s['archive_root'],s['ack'],collect=True))
    names={row['path'] for row in catalog['files']}
    for n in ['expected-0.pt','expected-1.pt','expected-state-0.json','expected-state-1.json','cold-0.json','cold-1.json','cold-0.stdout','cold-1.stdout','cold-0.stderr','cold-1.stderr','TR17-selfplay-snapshot-audit.json','TR17-real-input-parity.json','native-replay.json','frozen-batch-schedule.json']:
        assert 'packet/framework-v8-20261108T030742Z-83125c5af8/'+n in names,n
    checks.append('All authentic full-size cold/warm metadata inputs present in sealed original-byte catalog')
    sources={str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in ROOT.glob('*.py')}
    result={'status':'PASS','checks':checks,'inherited_tree_exact_file_counts':counts,'candidate_source_hashes':sources,'GPU_work':False,'science_credit':0,'actual_wall_seconds':time.monotonic()-began}
    save_new(ROOT/'reports/CPU_TAIL_CONTROL_REGRESSIONS.json',result)
    print(json.dumps(result))
    save_new(ROOT/'reports/preparation-control-regressions.json',{'aggregation_id':'framework-v9-control-regressions','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
