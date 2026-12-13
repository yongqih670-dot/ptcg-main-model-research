"""Identify the actual shared GPU entry argv before stopping only its unit."""
import ast,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=ROOT/'fenced_terminal_support.py';before=p.read_bytes()
(ROOT/'reports/fenced_terminal_support.before_GPU_entry.py').write_bytes(before)
s=before.decode('utf-8')
old=" assert str(root/'packet'/p['worker']) in command"
new=""" def owned_command(argv,packet,worker,arguments,gpu_index,python):
  if gpu_index is None:return str(packet/worker) in argv
  return type(gpu_index) is int and gpu_index==4 and argv==[str(python),'-I','-B',str(packet/'shared_gpu_entry.py'),worker,*arguments]
 assert owned_command(command,root/'packet',p['worker'],ticket['arguments'],ticket['GPU_index'],project/'.venv/bin/python')
 if ticket['GPU_index'] is not None:
  entries=[row for row in manifest if row['path']=='shared_gpu_entry.py'];assert len(entries)==1
  entry=root/'packet/shared_gpu_entry.py';assert entry.resolve()==entry and not entry.is_symlink()
  assert entry.stat().st_size==entries[0]['bytes'] and hashlib.sha256(entry.read_bytes()).hexdigest()==entries[0]['sha256']"""
assert s.count(old)==1;s=s.replace(old,new);ast.parse(s);p.write_text(s,encoding='utf-8')
print('GPU cleanup now matches the real shared-entry argv and hashes BOTH entry and worker; CPU path unchanged.')
