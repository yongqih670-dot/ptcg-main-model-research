"""Exact teacher action classes under the unchanged inherited encoder mask."""
import ast
from collections import Counter
import inspect
import numpy as np
from .agents import validate_action
from .token_features import forced_selection


def class_key_encoder(original):
    """Instrument the frozen encoder's own key, without duplicating its rules.

    The only added operation records the already-computed immutable class key.
    A zero-difference row check is mandatory at each supervised decision.
    """
    tree = ast.parse(inspect.getsource(original))
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if len(functions) != 1 or functions[0].name != 'encode':
        raise ValueError('Unexpected inherited encoder source')
    fn = functions[0]
    fn.name = 'pb2_encode_with_class_keys'
    fn.args.kwonlyargs.append(ast.arg(arg='__pb2_option_keys'))
    fn.args.kw_defaults.append(ast.Constant(value=None))

    class Capture(ast.NodeTransformer):
        count = 0

        def visit_If(self, node):
            self.generic_visit(node)
            expected = ast.dump(ast.parse('key not in classes', mode='eval').body)
            if ast.dump(node.test) != expected:
                return node
            self.count += 1
            record = ast.parse('if __pb2_option_keys is not None:\n    __pb2_option_keys[j] = key').body[0]
            return [record, node]

    capture = Capture()
    tree = capture.visit(tree)
    if capture.count != 1:
        raise ValueError('Inherited equivalence-key site differs')
    ast.fix_missing_locations(tree)
    namespace = dict(original.__globals__)
    exec(compile(tree, inspect.getsourcefile(original) + ':PB2-class-key-audit', 'exec'), namespace)
    return namespace[fn.name]


def canonical_teacher_decision(features, observation, tracker, forced_run, action, instrumented):
    """Return full conditional rows and class-equivalent teacher targets.

    This never enables a masked option or alters the inherited mask. Physical
    duplicate copies can map to successive remaining representatives; board
    targets and serial-sensitive skills retain the original encoder's keys.
    """
    validate_action(observation, action)
    sel = observation['select']
    if forced_selection(sel):
        return None
    n, b = len(sel['option']), features.b
    picked, steps = [], []
    if n > b.STOP:
        # The accepted overflow route is over complete raw-index support.
        for raw_target in list(action) + ([n] if len(action) < sel['maxCount'] else []):
            rows, mapping = features.make(observation, tracker, forced_run, picked)
            if any(features.field(row, 'oracle').any() for row in rows):
                raise ValueError('Hidden input in overflow supervision')
            steps.append({'rows': rows, 'mapping': mapping, 'n': n, 'target': raw_target, 'teacher_raw_target': raw_target})
            if raw_target != n:
                picked.append(raw_target)
        return {'steps': steps, 'canonical_action': picked, 'raw_action': list(action), 'remapped_picks': 0, 'route': 'unchanged-global-overflow'}

    def encode(prefix):
        row = np.zeros(b.OBS_SIZE, dtype=np.float32)
        original = np.zeros_like(row)
        keys = {}
        args = (observation, prefix, len(prefix) >= sel['minCount'], forced_run)
        instrumented(row, *args, tracker=tracker, __pb2_option_keys=keys)
        features.encode(original, *args, tracker=tracker)
        if not np.array_equal(row, original):
            raise ValueError('Class-key instrumentation changed encoder bytes')
        features.field(row, 'global_f')[b.GlobF.ACTOR_SEAT] = 0
        if features.field(row, 'oracle').any() or not np.isfinite(row).all():
            raise ValueError('Nonblind or nonfinite supervised input')
        mapping = np.full(b.MAX_OPTIONS, -1, dtype=np.int32)
        mapping[:n] = range(n)
        mapping[b.STOP] = n
        return row, mapping, keys

    first_row, first_mapping, original_keys = encode([])
    remapped = 0
    for raw_target in list(action) + ([n] if len(action) < sel['maxCount'] else []):
        row, mapping, keys = (first_row, first_mapping, original_keys) if not steps else encode(picked)
        mask = features.field(row, 'opt_mask')
        if raw_target == n:
            if not mask[b.STOP]:
                raise ValueError('Teacher STOP outside inherited legal mask')
            target = n
        else:
            if raw_target not in original_keys:
                raise ValueError('Teacher raw action lacks an inherited class')
            candidates = [j for j, key in keys.items() if key == original_keys[raw_target] and mask[j]]
            if len(candidates) != 1:
                raise ValueError('Teacher class lacks exactly one remaining representative')
            target = candidates[0]
            if target in picked:
                raise ValueError('Repeated canonical physical choice')
            picked.append(target)
            remapped += int(target != raw_target)
        steps.append({'rows': row[None], 'mapping': mapping[None], 'n': n, 'target': target, 'teacher_raw_target': raw_target})
    if Counter(original_keys[j] for j in action) != Counter(original_keys[j] for j in picked):
        raise ValueError('Teacher and canonical joint action classes differ')
    validate_action(observation, picked)
    return {'steps': steps, 'canonical_action': picked, 'raw_action': list(action), 'remapped_picks': remapped, 'route': 'unchanged-inherited-equivalence-classes'}
