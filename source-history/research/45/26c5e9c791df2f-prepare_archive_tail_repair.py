"""Prepare an inactive control-only patch; never edits the frozen measurement."""
import ast, datetime, hashlib, json, pathlib, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEST = ROOT / 'reports' / 'inactive-archive-tail-repair'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    began = time.monotonic()
    DEST.mkdir()
    original = (ROOT / 'full_worker.py').read_bytes()
    text = original.decode('utf-8')
    old = " def archive_keepalive():\r\n  decision=backend.cadence.decision(30,recovery_reserve())"
    if old not in text:
        old = old.replace('\r\n', '\n')
    nl = '\r\n' if '\r\n' in text else '\n'
    new = nl.join([
        ' def archive_keepalive():',
        "  if args.arm=='B':",
        '   decision=backend.cadence.decision(30,reserve.estimate(0,0,False))',
        '  else:',
        '   decision=backend.cadence.decision(30,recovery_reserve())'])
    assert text.count(old) == 1
    text = text.replace(old, new)
    old = ' completed=copy.deepcopy(partial)' + nl + " timing.base('full_update_and_opponent_publication')"
    new = ' completed=copy.deepcopy(partial)' + nl + " if args.arm=='B':save()" + nl + " timing.base('full_update_and_opponent_publication')"
    assert text.count(old) == 1
    text = text.replace(old, new)
    patched = text.encode('utf-8')
    ast.parse(patched)
    (DEST / 'full_worker.py').write_bytes(patched)

    # Specialize only the two new, explicit B branches to A; the complete
    # original program (including optimizer, schedule and RNG calls) must match.
    class APath(ast.NodeTransformer):
        def visit_If(self, node):
            self.generic_visit(node)
            if ast.dump(node.test) == ast.dump(ast.parse("args.arm=='B'", mode='eval').body):
                if any(isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'decision' for t in x.targets) for x in node.body):
                    return node.orelse
                if len(node.body) == 1 and isinstance(node.body[0], ast.Expr) and ast.dump(node.body[0].value) == ast.dump(ast.parse('save()', mode='eval').body):
                    return []
            return node
    assert ast.dump(APath().visit(ast.parse(patched))) == ast.dump(ast.parse(original))
    report = {
        'status': 'INACTIVE_PATCH_PREPARED_NOT_ACCEPTED',
        'at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'frozen_original_sha256': sha(original), 'candidate_sha256': sha(patched),
        'original_A_success_path_complete_AST_exact': True,
        'B_changes': [
            'Archive keepalive admits one bounded operation against the original durable publication reserve.',
            'A genuine full-state/full-ACK save precedes final version/league publication.'
        ],
        'new_computation_complete_save_reserve_unchanged': True,
        'reliable_full_graph_ACK_gap_hard_seconds': 800,
        'independent_watchdog_unchanged': True,
        'optimizer_model_math_native_input_RNG_schedules_unchanged': True,
        'GPU_authority': False, 'performance_sample_replacement': False,
        'CPU_actual_full_size_tail_acceptance_still_required': True,
        'science_credit': 0,
    }
    (DEST / 'PATCH_REVIEW.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    fee = {'aggregation_id': 'framework-v8-inactive-tail-patch-preparation', 'kind': 'CPU',
           'charged_seconds': time.monotonic()-began, 'science_credit': 0}
    (ROOT / 'reports/preparation-inactive-tail-patch.json').write_text(json.dumps(fee, indent=2), encoding='utf-8')
    print(json.dumps(report))

if __name__ == '__main__':
    main()
