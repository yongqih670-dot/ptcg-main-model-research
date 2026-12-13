"""Opt-in bounded reuse of integer gather positions, never tensors or logits.

The cache is process local and disposable. Keys contain the complete mapping
bytes, shape, dtype, raw candidate count, STOP and model/feature schema. Every
lookup observes current bytes. Masked scores and hidden states always come
from the current forward pass. The original last-occurrence mapping rule and
the exact scalar-gather/stack order are preserved, including overflow STOP.
"""
from collections import OrderedDict
import sys

FLAG = 'framework_candidate_action_map_cache'
VERSION = 'tr17-action-map-v1'


def model_schema(model):
    return (VERSION, bool(getattr(model, 'recurrent', False)),
            tuple((name, tuple(p.shape), str(p.dtype), str(p.device))
                  for name, p in model.named_parameters()))


def compile_positions(mapping, n):
    indices = {int(t): (i, j) for i, row in enumerate(mapping)
               for j, t in enumerate(row) if 0 <= t < n}
    if len(indices) != n:
        raise ValueError('Missing raw candidate')
    return tuple(indices[j] for j in range(n))


class ActionPlanCache:
    def __init__(self, schema, *, max_entries=256, max_bytes=2**20):
        if type(max_entries) is not int or not 0 < max_entries <= 256:
            raise ValueError('Bounded entry count required')
        if type(max_bytes) is not int or not 0 < max_bytes <= 2**20:
            raise ValueError('Bounded cache bytes required')
        self.schema = schema
        self.max_entries, self.max_bytes = max_entries, max_bytes
        self.entries = OrderedDict()
        self.bytes = self.hits = self.misses = self.evictions = 0

    def check_model(self, model):
        if model_schema(model) != self.schema:
            self.clear()
            raise ValueError('Action cache model schema/device/precision changed; rebuild required')

    def clear(self):
        self.entries.clear()
        self.bytes = 0

    def positions(self, mapping, n, stop):
        # Unknown array contracts use the original compiler, without reuse.
        if getattr(mapping, 'ndim', None) != 2 or mapping.dtype.kind not in 'iu':
            return compile_positions(mapping, n)
        if mapping.nbytes > self.max_bytes // 2:
            return compile_positions(mapping, n)
        content = mapping.tobytes(order='C')
        key = (mapping.dtype.str, mapping.shape, n, stop, content)
        found = self.entries.get(key)
        if found is not None:
            self.hits += 1
            self.entries.move_to_end(key)
            return found[0]
        positions = compile_positions(mapping, n)
        self.misses += 1
        # Charge Python containers/ints conservatively, including LRU links.
        charge = (sys.getsizeof(content) + sys.getsizeof(key) + sys.getsizeof(positions)
                  + sum(sys.getsizeof(p) + 2 * sys.getsizeof(0) for p in positions) + 512)
        if charge <= self.max_bytes:
            while self.entries and (self.bytes + charge > self.max_bytes or len(self.entries) >= self.max_entries):
                _, (_, old_charge) = self.entries.popitem(last=False)
                self.bytes -= old_charge
                self.evictions += 1
            self.entries[key] = (positions, charge)
            self.bytes += charge
        return positions


def configure(model, config):
    enabled = config.get(FLAG, False)
    if type(enabled) is not bool:
        raise ValueError('Candidate action cache flag must be an explicit boolean')
    # Derived state is intentionally absent from state_dict/checkpoints.
    model._tr17_action_plan_cache = ActionPlanCache(model_schema(model)) if enabled else None
    return model._tr17_action_plan_cache
