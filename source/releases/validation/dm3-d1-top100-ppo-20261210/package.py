"""Build the immutable selected DM3 package from the matching reviewed ancestor."""
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STAGE = ROOT / 'research/autonomy/activations/DM3-top100-bc-and-league-ppo-20261210'
CAP_BYTES = int(197.7 * 2**20)
D1 = '888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489'
ANCESTOR_PURE = HERE.parent / 'pb2-four-model-ladder-20261114/D'
ANCESTOR_ENERGY = HERE.parent / 'dm2-d1-top10-ppo-20261210'

spec = importlib.util.spec_from_file_location('reviewed_dm2_package', ANCESTOR_ENERGY / 'package.py')
reviewed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reviewed)
verified_member_map = reviewed.verified_member_map


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(item):
    path = (ROOT / item['path']).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError('A package source escaped the workspace')
    data = path.read_bytes()
    if sha(data) != item['sha256']:
        raise ValueError('Frozen package source changed')
    return data


def members():
    selection = json.loads((STAGE / 'PANEL_C_SELECTION.json').read_bytes())
    match = json.loads((STAGE / 'PANEL_C.json').read_bytes())
    arm = selection['selected']
    if (arm not in ('DM3_D1', 'DM3_D1_ENERGY_V2') or match['BO3'] != 400 or not match['zero_protocol_failures']
            or set(match['summaries']) != {arm}):
        raise ValueError('Package requires the fully qualified C challenge and frozen A+B selection')
    state = json.loads((ROOT / 'research/autonomy/state.json').read_bytes())
    origin = state['forward_phases']['DM3']['arms']['D']
    if not origin['training_finished'] or origin['actual_effective_unique'] < 163925:
        raise ValueError('Package requires the fixed DM3 PPO endpoint')
    endpoint = origin['exported_endpoint']
    energy = arm == 'DM3_D1_ENERGY_V2'
    ancestor = ANCESTOR_ENERGY if energy else ANCESTOR_PURE
    ancestor_file = ancestor / 'submission.tar.gz'
    if energy:
        receipt = json.loads((ancestor / 'PACKAGE_PARITY.json').read_bytes())
        expected_archive_sha = receipt['archive']['sha256']
    else:
        receipt = json.loads((ancestor / 'release.json').read_bytes())
        expected_archive_sha = receipt['archive_sha256']
    if sha(ancestor_file.read_bytes()) != expected_archive_sha:
        raise ValueError('Reviewed ancestor archive changed')
    files, claim = verified_member_map(ancestor_file)
    if not {'main.py', 'deck.csv', 'bundle/deck.csv', 'bundle/model.pt', 'agent-spec.json'} <= files.keys():
        raise ValueError('Reviewed native entrypoint structure differs')
    if ('energy_rule.py' in files) != energy:
        raise ValueError('Reviewed ancestor has incorrect energy rule wiring')
    data, model = checked(endpoint['deck']), checked(endpoint['model'])
    deck = sorted(map(int, data.decode('utf-8-sig').split()))
    if len(deck) != 60 or sha(json.dumps(deck, separators=(',', ':')).encode()) != D1:
        raise ValueError('The exact D1 deck is required in the exported package')
    spec = json.loads(files['agent-spec.json'])
    spec.update(id=arm, path='bundle', model_sha256=endpoint['model']['sha256'], exact_deck_sha256=D1)
    encoded = json.dumps(spec, indent=2).encode()
    files.update({'deck.csv': data, 'bundle/deck.csv': data, 'bundle/model.pt': model,
                  'agent-spec.json': encoded, 'bundle/spec.json': encoded})
    if energy:
        proof = json.loads((STAGE / 'ENERGY_RULE_V2_ACCEPTANCE.json').read_bytes())
        if not proof['exact_output_match']:
            raise ValueError('The frozen energy v2 rule did not pass native replay validation')
        files['energy_rule.py'] = checked(proof['v2'])
    files['bundle/PB2-scientific-provenance.json'] = json.dumps({
        'frozen_arm': arm, 'exact_deck_sha256': D1, 'model_sha256': endpoint['model']['sha256'],
        'actual_effective_unique': origin['actual_effective_unique'],
        'phase_new_effective_unique': origin['actual_effective_unique'] - 98389,
        'independent_full_state': origin['latest_state_seal']['sha256'], 'Kaggle_uploads': 0,
    }, indent=2).encode()
    manifest = {**claim, 'marker': 'DM3-top100-bc-and-league-ppo-20261210', 'role': arm,
                'exact_deck_sha256': D1, 'model_sha256': endpoint['model']['sha256'], 'energy_rule_enabled': energy,
                'energy_rule_revision': 2 if energy else None, 'reviewed_base_archive_sha256': expected_archive_sha,
                'files': {name: sha(value) for name, value in sorted(files.items()) if name != 'package-manifest.json'}}
    files['package-manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    return files


def freeze():
    requested = members()
    archive = HERE / 'submission.tar.gz'
    if not archive.exists():
        temporary = HERE / 'submission.tar.gz.partial'
        with temporary.open('xb') as raw:
            with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as zipped:
                with tarfile.open(fileobj=zipped, mode='w') as output:
                    for name, value in sorted(requested.items()):
                        token = tarfile.TarInfo(name)
                        token.size = len(value)
                        output.addfile(token, io.BytesIO(value))
        if not 0 < temporary.stat().st_size < CAP_BYTES:
            raise ValueError('The DM3 release exceeds the requested 197.7 MiB cap')
        temporary.replace(archive)
    actual, _ = verified_member_map(archive)
    if actual != requested:
        raise ValueError('Existing DM3 archive differs from the frozen selected package')
    sidecar = HERE / 'package-manifest.json'
    if not sidecar.exists():
        with sidecar.open('xb') as out:
            out.write(requested[sidecar.name])
    if sidecar.read_bytes() != requested[sidecar.name]:
        raise ValueError('Archive and sidecar manifests differ')
    return archive


if __name__ == '__main__':
    print(freeze())
