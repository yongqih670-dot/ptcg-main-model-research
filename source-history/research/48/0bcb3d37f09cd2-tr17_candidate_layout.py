"""Bounded immutable replay METADATA plans. Numerical rows are always live.

No rows, hidden states, logits, parameters or gradients are retained in caches.
Keys bind complete ordering/identity/selection metadata and array layout;
mapping values use their full bytes. Row values/masks are not memoized.
"""
from collections import OrderedDict
import sys

IDENTITY=('decision_namespace','series_id','round','learner_seat','policy_version',
          'sequence_index','sequence_start','terminal')

def signature(decisions):
    result=[]
    for d in decisions:
        steps=[]
        for s in d['steps']:
            rows=s['rows'];mapping=s['mapping']
            steps.append((tuple(rows.shape),rows.dtype.str,tuple(rows.strides),
                          tuple(mapping.shape),mapping.dtype.str,mapping.tobytes(),s['n'],s['target']))
        result.append((tuple(d.get(k) for k in IDENTITY),tuple(steps)))
    return tuple(result)

def size(value):
    if isinstance(value,tuple):return sys.getsizeof(value)+sum(size(v) for v in value)
    return sys.getsizeof(value)

class BatchLayouts:
    def __init__(self,maximum_bytes=2**20,maximum_entries=16):
        if not 0<maximum_bytes<=2**20 or not 0<maximum_entries<=16:raise ValueError('Bounded replay metadata required')
        self.maximum_bytes=maximum_bytes;self.maximum_entries=maximum_entries
        self.cache=OrderedDict();self.bytes=0;self.builds=0;self.hits=0
    def get(self,decisions,recurrent):
        from .tr17_policy_extensions import complete_sequences
        key=(bool(recurrent),signature(decisions))
        found=self.cache.get(key)
        if found is not None:self.hits+=1;self.cache.move_to_end(key);return found[0]
        groups=tuple(tuple(g) for g in complete_sequences(decisions)) if recurrent else ()
        paths=tuple((i,j,len(s['rows'])) for i,d in enumerate(decisions) for j,s in enumerate(d['steps']))
        plan=(groups,paths);charge=size(key)+size(plan)+512;self.builds+=1
        if charge<=self.maximum_bytes:
            while self.cache and (len(self.cache)>=self.maximum_entries or self.bytes+charge>self.maximum_bytes):
                _,(_,old)=self.cache.popitem(last=False);self.bytes-=old
            self.cache[key]=(plan,charge);self.bytes+=charge
        return plan

class SequenceEnds:
    """One complete group-content key; no permutation/RNG/cursor caching."""
    def __init__(self):self.key=None;self.ends=None;self.builds=0;self.hits=0
    def get(self,groups):
        key=tuple(tuple(g) for g in groups)
        if key==self.key:self.hits+=1;return self.ends
        # Bound only cached metadata, always preserve original fallback.
        ends=frozenset(g[-1] for g in groups)
        self.builds+=1
        if size(key)+size(tuple(ends))<=2**20:self.key=key;self.ends=ends
        else:self.key=self.ends=None
        return ends
