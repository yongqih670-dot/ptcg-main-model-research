"""Track only the just-created local process subtree by PID plus creation time."""
import psutil
class OwnedProcesses:
 def __init__(self,child):
  self.child=child;self.owner=psutil.Process().username();self.births={};self.remember(child.pid);self.refresh()
 def remember(self,pid):
  try:
   p=psutil.Process(pid)
   if p.username()!=self.owner:raise ValueError('Owned child account mismatch')
   self.births.setdefault(pid,p.create_time())
  except psutil.NoSuchProcess:pass
 def refresh(self):
  try:
   p=psutil.Process(self.child.pid)
   if p.create_time()!=self.births.get(p.pid):return
   for c in p.children(recursive=True):self.remember(c.pid)
  except psutil.NoSuchProcess:pass
 def alive(self):
  found=[]
  for pid,birth in self.births.items():
   try:
    p=psutil.Process(pid)
    if p.create_time()==birth and p.is_running():found.append(p)
   except psutil.NoSuchProcess:pass
  return found
 def stop(self):
  self.refresh();errors=[]
  for p in reversed(self.alive()):
   try:
    if p.create_time()==self.births[p.pid] and p.username()==self.owner:p.kill()
   except psutil.NoSuchProcess:pass
   except BaseException as e:errors.append(str(e))
  _,remaining=psutil.wait_procs(self.alive(),timeout=.5)
  return errors+[f'Owned process not reaped: {p.pid}' for p in remaining]
 def proof(self):
  live={p.pid for p in self.alive()}
  return [{'pid':pid,'create_time':birth,'alive':pid in live} for pid,birth in self.births.items()]
