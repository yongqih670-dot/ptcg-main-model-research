"""Append tactical channels to byte-identical inherited encoded rows."""
import numpy as np
from .tr17_rl_core import RLFeatures as OriginalFeatures
from .replay_data import actor_observation
from .nt1_tactics import encode_tactics
class TacticalFeatures(OriginalFeatures):
 def __init__(self,bundle,mode):super().__init__(bundle);self.mode=mode
 def make(self,obs,tracker,forced_run,picked):
  obs=actor_observation(obs);rows,mappings=super().make(obs,tracker,forced_run,picked)
  extra=[]
  for mapping in mappings:
   state,options=encode_tactics(obs,tracker,mapping,self.mode);extra.append(np.concatenate([state,options]))
  return np.concatenate([rows,np.stack(extra)],axis=1),mappings
