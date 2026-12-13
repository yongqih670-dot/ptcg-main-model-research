"""Inactive forward process-exit repair; frozen failed source is untouched."""
import ast,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'reports/inactive-process-exit-repair'
def main():
 DEST.mkdir()
 old=(ROOT/'checkpoint_watchdog.py').read_bytes();s=old.decode('utf-8').replace('\r\n','\n')
 replacements=[
  ('peak_RSS=0;resource_samples=0;last_resource_publish=0.','peak_RSS=0;resource_samples=0;last_resource_publish=0.;exited_RSS_process_races=0'),
  ('global peak_RSS,resource_samples,last_resource_publish','global peak_RSS,resource_samples,last_resource_publish,exited_RSS_process_races'),
  ('except FileNotFoundError:pass','except (FileNotFoundError,ProcessLookupError):exited_RSS_process_races+=1'),
  ("'cgroup_memory_is_separate':True","'cgroup_memory_is_separate':True,'exited_process_races':exited_RSS_process_races"),
  ("'RSS_samples':resource_samples", "'RSS_samples':resource_samples,'exited_process_races':exited_RSS_process_races")]
 for before,after in replacements:
  assert before in s,before;s=s.replace(before,after)
 # ProcessLookupError also means an already-exited owned process group during
 # timeout cleanup. Permission errors and foreign group identities still fail.
 one="if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)"
 s=s.replace(one,"stop_owned_child_group(child)")
 s=s.replace("if os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)","stop_owned_child_group(child)")
 helper="""def stop_owned_child_group(child):
 if child.poll() is not None:return
 try:
  if os.getpgid(child.pid)!=child.pid:raise ValueError('Owned child process-group identity changed')
  os.killpg(child.pid,signal.SIGKILL)
 except ProcessLookupError:
  pass  # Kernel confirms that the owned task/group has already exited.

"""
 marker='try:\n while child.poll() is None:'
 assert marker in s;s=s.replace(marker,helper+marker,1)
 ast.parse(s);(DEST/'checkpoint_watchdog.py').write_bytes(s.encode('utf-8'))
 # Keep unavailable GPU birth identity fail closed, while preserving its XML
 # and the exact ESRCH error instead of losing the last raw sensor frame.
 sensor=(ROOT/'idle_gpu_sensor.py').read_bytes();text=sensor.decode('utf-8').replace('\r\n','\n')
 assert text.count('except (FileNotFoundError,PermissionError) as error:')==1
 text=text.replace('except (FileNotFoundError,PermissionError) as error:','except (FileNotFoundError,ProcessLookupError,PermissionError) as error:')
 ast.parse(text);(DEST/'idle_gpu_sensor.py').write_bytes(text.encode('utf-8'))
 # Cold timeout remains a failure; only cleanup no longer masks it with ESRCH.
 worker=(ROOT/'full_worker.py').read_bytes();text=worker.decode('utf-8').replace('\r\n','\n')
 old_line='      if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)'
 new_line="      from process_exit_guard import stop_owned_child_group\n      stop_owned_child_group(child)"
 assert text.count(old_line)==1;text=text.replace(old_line,new_line)
 ast.parse(text);(DEST/'full_worker.py').write_bytes(text.encode('utf-8'))
 # Identical group cleanup function is directly CPU tested as well.
 (DEST/'process_exit_guard.py').write_text('import os,signal\n'+helper,encoding='utf-8')
 report={'status':'INACTIVE_PROCESS_EXIT_REPAIR_PREPARED_NEEDS_ACTUAL_CPU_ACCEPTANCE','original_watchdog_sha256':hashlib.sha256(old).hexdigest(),'candidate_watchdog_sha256':hashlib.sha256((DEST/'checkpoint_watchdog.py').read_bytes()).hexdigest(),'scope':'Only ENOENT/ESRCH from exited processes; no PermissionError/foreign identity/unknown GPU imputation bypass','sampling_interval_seconds':.5,'reliable_bound_seconds':800,'finite_clock_and_child_group_identity_gates_unchanged':True,'PPO_native_model_optimizer_RNG_equations_unchanged':True,'GPU_authority':False,'scientific_credit':0}
 (DEST/'PATCH_REVIEW.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
if __name__=='__main__':main()
