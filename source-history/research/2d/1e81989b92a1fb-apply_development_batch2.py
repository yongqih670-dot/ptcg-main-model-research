"""Last permitted development batch: Windows audited argv and exact negatives."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with (R/'reports/DEVELOPMENT_BATCH_2_START.json').open('x',encoding='utf-8') as f:json.dump({'batch':2,'before':{p.name:sha(p) for p in R.glob('*.py')},'reason':'Windows subprocess audit provides a command-line string; whitelist exact internally constructed command line, never a shell or project-path test injection. Tighten negative checks to their intended causal failures.'},f,indent=2)
p=R/'cpu_control_entry.py';s=p.read_text(encoding='utf-8').replace('import argparse,base64,copy,gzip,hashlib,json,os,sys,time,uuid','import argparse,base64,copy,gzip,hashlib,json,os,subprocess,sys,time,uuid')
s=s.replace("SCENARIOS=('normal'", "AUTHORIZED_COMMANDS=set()\nSCENARIOS=('normal'",1)
old="  if not isinstance(argv,(list,tuple)) or len(argv)<4 or Path(argv[0]).resolve()!=Path(sys.executable).resolve() or argv[1]!='-B' or Path(argv[2]).resolve()!=ROOT/'round_controller.py' or argv[3]!='--cpu-control-serve':raise PermissionError('CPU_ONLY_CAPABILITY: only owned official CPU reader subprocess allowed')"
new="  encoded=argv if isinstance(argv,str) else subprocess.list2cmdline(argv)\n  if encoded not in AUTHORIZED_COMMANDS or args[0] is not None and Path(args[0]).resolve()!=Path(sys.executable).resolve():raise PermissionError('CPU_ONLY_CAPABILITY: only exact owned official CPU reader command allowed')"
assert old in s;s=s.replace(old,new)
old="  session=Session([sys.executable,'-B',str(ROOT/'round_controller.py'),'--cpu-control-serve','--params',str(params_path)],params,folder/'session',25,5,expected_uid=psutil.Process().username(),transport_kind='LOCAL_CPU_CHILD')"
new="  command=[sys.executable,'-B',str(ROOT/'round_controller.py'),'--cpu-control-serve','--params',str(params_path)]\n  AUTHORIZED_COMMANDS.add(subprocess.list2cmdline(command))\n  session=Session(command,params,folder/'session',25,5,expected_uid=psutil.Process().username(),transport_kind='LOCAL_CPU_CHILD')"
assert old in s;s=s.replace(old,new);p.write_text(s,encoding='utf-8')
p=R/'run_cpu_suite.py';s=p.read_text(encoding='utf-8');needle="            if scenario=='missing_terminal' and passed:passed=detail['normal_native_exit']==0 and detail['file_ended_monotonic_ns'] is not None"
new="""            if not expected and passed:
                reason=detail['primary_error']['error'];required={'missing_file':'Retained original changed','bad_sha':'Raw chunk integrity','bad_ACK_identity':'Frozen ACK identity mismatch','missing_terminal':'before expected event','primary_and_cleanup':'Raw chunk integrity'}[scenario]
                passed=required in reason and detail['peer_entry'] is not None and detail['session_report'] is not None and detail['session_report']['hello'] is not None
            if scenario=='missing_terminal' and passed:passed=detail['normal_native_exit']==0 and detail['file_ended_monotonic_ns'] is not None"""
assert needle in s;s=s.replace(needle,new);p.write_text(s,encoding='utf-8')
print('DEVELOPMENT_BATCH_2_FINAL_CORRECTIONS_APPLIED')
