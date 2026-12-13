import os,signal
def stop_owned_child_group(child):
 if child.poll() is not None:return
 try:
  if os.getpgid(child.pid)!=child.pid:raise ValueError('Owned child process-group identity changed')
  os.killpg(child.pid,signal.SIGKILL)
 except ProcessLookupError:
  pass  # Kernel confirms that the owned task/group has already exited.

