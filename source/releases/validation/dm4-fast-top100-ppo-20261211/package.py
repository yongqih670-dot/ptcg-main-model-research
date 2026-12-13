"""Build the selected pure DM4 archive from the reviewed PB2 D entrypoint."""
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile


HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
STAGE=ROOT/'research/autonomy/activations/DM4-fast-cuda-top100-bc-ppo-20261211'
ANCESTOR=HERE.parent/'pb2-four-model-ladder-20261114/D'
CAP_BYTES=int(197.7*2**20)
D1='888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489'

module_spec=importlib.util.spec_from_file_location('reviewed_DM4_packaging',HERE.parent/'dm2-d1-top10-ppo-20261210/package.py')
reviewed=importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(reviewed)
verified_member_map=reviewed.verified_member_map


def sha(data):
    return hashlib.sha256(data).hexdigest()


def members():
    selection=json.loads((STAGE/'PANEL_C_SELECTION.json').read_bytes())
    arm=selection['chosen']
    if arm not in ('DM4_BC','DM4_D1'):
        raise ValueError('Only the frozen pure DM4 candidate can be packaged')
    for target in ('DM3_D1','DM2_INCUMBENT'):
        match=json.loads((STAGE/f'PANEL_C_{target}.json').read_bytes())
        if (match['BO3']!=400 or not match['zero_protocol_failures'] or set(match['summaries'])!={arm}
                or match['comparison_target']!=target):
            raise ValueError('Both complete fixed C challenges must match the same pure candidate')
    parent=ANCESTOR/'submission.tar.gz'
    parent_sha=json.loads((ANCESTOR/'release.json').read_bytes())['archive_sha256']
    if sha(parent.read_bytes())!=parent_sha:
        raise ValueError('Reviewed deployment base archive changed')
    files,manifest=verified_member_map(parent)
    if not {'main.py','deck.csv','agent-spec.json','bundle/deck.csv','bundle/model.pt'}<=files.keys() or 'energy_rule.py' in files:
        raise ValueError('The reviewed base does not match the unmodified pure deployment path')
    source=ROOT/'agents/learned'/('dm4-BC-endpoint' if arm=='DM4_BC' else 'dm4-D1-ppo-endpoint')
    endpoint=json.loads((source/'spec.json').read_bytes())
    model=(source/'model.pt').read_bytes()
    deck=(source/'deck.csv').read_bytes()
    cards=sorted(map(int,deck.decode('utf-8-sig').split()))
    if (len(cards)!=60 or sha(json.dumps(cards,separators=(',',':')).encode())!=D1 or sha(model)!=endpoint['model_sha256']
            or not endpoint['pure_actor'] or endpoint['id']!=arm):
        raise ValueError('Selected scientific model or exact D1 list differs')
    spec=json.loads(files['agent-spec.json'])
    spec.update(id=arm,path='bundle',model_sha256=endpoint['model_sha256'],exact_deck_sha256=D1)
    data=json.dumps(spec,indent=2).encode()
    files.update({'deck.csv':deck,'bundle/deck.csv':deck,'bundle/model.pt':model,'agent-spec.json':data,'bundle/spec.json':data})
    files['bundle/PB2-scientific-provenance.json']=json.dumps({'role':arm,'scientific_origin':endpoint['DM4_scientific_origin'],
                                                           'exact_deck_sha256':D1,'model_sha256':sha(model),
                                                           'Kaggle_uploads':0},indent=2).encode()
    manifest.update(marker='DM4-fast-cuda-top100-bc-ppo-20261211',role=arm,reviewed_base_archive_sha256=parent_sha,
                    energy_rule_enabled=False,model_sha256=sha(model),exact_deck_sha256=D1,
                    files={name:sha(value) for name,value in sorted(files.items()) if name!='package-manifest.json'})
    files['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
    return files


def freeze():
    requested=members()
    target=HERE/'submission.tar.gz'
    if not target.exists():
        temporary=HERE/'submission.tar.gz.partial'
        with temporary.open('xb') as raw:
            with gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as zipped:
                with tarfile.open(fileobj=zipped,mode='w') as output:
                    for name,value in sorted(requested.items()):
                        member=tarfile.TarInfo(name)
                        member.size=len(value)
                        output.addfile(member,io.BytesIO(value))
        if not 0<temporary.stat().st_size<CAP_BYTES:
            raise ValueError('DM4 package violates the 197.7 MiB cap')
        temporary.replace(target)
    actual,_=verified_member_map(target)
    if actual!=requested:
        raise ValueError('Existing DM4 archive differs from the selected pure arm')
    sidecar=HERE/'package-manifest.json'
    if not sidecar.exists():
        with sidecar.open('xb') as stream:
            stream.write(requested[sidecar.name])
    if sidecar.read_bytes()!=requested[sidecar.name]:
        raise ValueError('DM4 manifest and release archive differ')
    return target


if __name__=='__main__':
    print(freeze())
