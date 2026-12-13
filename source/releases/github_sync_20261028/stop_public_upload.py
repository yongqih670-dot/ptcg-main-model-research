from pathlib import Path
import json, time, psutil, hashlib

BASE = Path(__file__).resolve().parent
expected = {36884: 1793201278.1703389, 52472: 1793201278.1892104}
proof = {'requested_action': 'Stop all full training dataset/recovery uploads and retries', 'at_unix': time.time(), 'targets': [], 'training_processes_targeted': []}
(BASE / 'FULL_DATA_UPLOAD_CANCELLED.json').write_text(json.dumps({'cancelled': True, 'at_unix': time.time(), 'authority': 'User 2026-10-29: stop complete training data and recovery archive uploads/retries; remove related GitHub assets; retain local/server data.'}, indent=2) + '\n', encoding='utf-8')
parent = None
try:
    parent = psutil.Process(52472)
    assert abs(parent.create_time() - expected[52472]) < .01
    assert any(x.replace('\\', '/').endswith('/publish_public_parts.py') for x in parent.cmdline())
    parent.suspend()
except psutil.NoSuchProcess:
    parent = None
children = parent.children(recursive=True) if parent else []
for child in children:
    try:
        cmd = child.cmdline()
        assert child.name().lower() == 'gh.exe' and 'snapshot-20261028' in cmd and 'yongqih670-dot/ptcg-main-model-research' in cmd
        proof['targets'].append({'pid': child.pid, 'created': child.create_time(), 'kind': 'own GitHub upload worker'})
        child.kill()
    except psutil.NoSuchProcess:
        pass
for pid in [52472, 36884]:
    try:
        p = psutil.Process(pid)
        assert abs(p.create_time() - expected[pid]) < .01
        assert any(x.replace('\\', '/').endswith('/publish_public_parts.py') for x in p.cmdline())
        proof['targets'].append({'pid': pid, 'created': p.create_time(), 'kind': 'own finite publication process'})
        p.kill()
    except psutil.NoSuchProcess:
        pass
psutil.wait_procs(children, timeout=10)
remaining = []
for row in proof['targets']:
    try:
        p = psutil.Process(row['pid'])
        if abs(p.create_time() - row['created']) < .01:
            remaining.append(row['pid'])
    except psutil.NoSuchProcess:
        pass
proof['remaining_identical_processes'] = remaining
proof['original_training_and_recovery_files_deleted'] = 0
(BASE / 'public-upload-stop-receipt.local.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof, indent=2))
assert not remaining
