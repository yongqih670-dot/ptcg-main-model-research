"""Apply the existing1800s CPU job limit to preparation through terminal."""
import ast,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=ROOT/'run_job.py';s=p.read_text(encoding='utf-8')
anchor="  if protocol is not None:packet.update(benchmark_case="
assert anchor in s
s=s.replace(anchor,"  if a.kind=='CPU':\n   packet.update(CPU_whole_started_unix=case_started_unix,CPU_whole_deadline_unix=case_started_unix+1800)\n   packet['maximum_seconds']=min(a.seconds,int(case_started_unix+1800-time.time()-30))\n   if packet['maximum_seconds']<60 or a.worker=='capacity_scope_worker.py' and packet['maximum_seconds']!=300:raise TimeoutError('CPU preparation cannot fit original1800s whole-job bound')\n"+anchor)
s=s.replace("else time.time()+a.seconds+90", "else packet['CPU_whole_deadline_unix']-30")
s=s.replace("else a.seconds+90\n   d=exchange", "else max(1,packet['CPU_whole_deadline_unix']-time.time()-30)\n   d=exchange")
s=s.replace("timeout=a.seconds+90)","timeout=min(a.seconds+90,max(1,packet['CPU_whole_deadline_unix']-time.time()-30)))")
ast.parse(s);p.write_text(s,encoding='utf-8')
p=ROOT/'remote_job.py';s=p.read_text(encoding='utf-8')
anchor="if P.get('wire_fixture_no_cache') and"
assert anchor in s
s=s.replace(anchor,"if P['kind']=='CPU':\n if P['CPU_whole_deadline_unix']!=P['CPU_whole_started_unix']+1800 or not 0<P['maximum_seconds']<=1800 or time.time()+P['maximum_seconds']>P['CPU_whole_deadline_unix']:raise ValueError('CPU whole-job1800s bound differs')\n signal.alarm(max(1,int(P['CPU_whole_deadline_unix']-time.time())))\n"+anchor,1)
anchor="with (case/'ticket.json').open('x') as f:"
assert anchor in s
s=s.replace(anchor,"if P['kind']=='CPU':ticket.update(CPU_whole_started_unix=P['CPU_whole_started_unix'],CPU_whole_deadline_unix=P['CPU_whole_deadline_unix']);ticket['deadline_unix']=min(ticket['deadline_unix'],P['CPU_whole_deadline_unix']-5)\n"+anchor)
ast.parse(s);p.write_text(s,encoding='utf-8')
p=ROOT/'complete_forward_framework.py';s=p.read_text(encoding='utf-8').replace('seconds=1850','seconds=1800');p.write_text(s,encoding='utf-8')
print('CPU preparation/SSH/execution/cleanup share the unchanged1800s whole bound.')
