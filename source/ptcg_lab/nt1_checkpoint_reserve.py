"""Conservative engineering reserve; the800-second hard limit is unchanged."""
import math

class CheckpointReserve:
 def __init__(self):self.high_water_seconds=0.
 def observe(self,seconds):
  if type(seconds) not in (float,int) or not math.isfinite(seconds) or seconds<0:raise ValueError('Finite actual commit duration required')
  self.high_water_seconds=max(self.high_water_seconds,seconds)
 def estimate(self,unstaged_bytes,unstaged_references,model_unsealed):
  if type(unstaged_bytes) is not int or unstaged_bytes<0 or type(unstaged_references) is not int or unstaged_references<0:
   raise ValueError('Actual pending staging counts required')
  # Source verification, durable copy, independent complete read and archive
  # admission, plus metadata cost. Small duplicate commits cannot erase peaks.
  work_seconds=(4*unstaged_bytes+2*(128*2**20 if model_unsealed else 0))/(4*2**20)
  return max(240.,2*self.high_water_seconds+30.,1.5*work_seconds+2*unstaged_references+30.)
