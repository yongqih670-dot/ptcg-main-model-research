"""Rebuild only the selected pure DM5 candidate from the verified DM4 entry."""
import importlib.util
from pathlib import Path
import json,hashlib,gzip,tarfile,io
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
STAGE=ROOT/'research/autonomy/activations/DM5-specialist-league-controlled-ppo-20261212'
PRIOR=HERE.parent/'dm4-fast-top100-ppo-20261211'
CAP_BYTES=int(197.7*2**20)
D1='888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489'
def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_bytes())
def blob(spec):return (json.dumps(spec,sort_keys=True,indent=2)+'\n').encode()
module_spec=importlib.util.spec_from_file_location('dm4_reviewed_packaging',PRIOR/'package.py')
reviewed=importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(reviewed)
verified_member_map=reviewed.verified_member_map
def members():
    selection=read(STAGE/'CANDIDATE_SELECTION.json')
    arm=selection['chosen']
    origin={'DM5_A_ORIGINAL':'dm5-A-original-ppo-endpoint','DM5_B_SPECIALIST':'dm5-B-specialist-ppo-endpoint'}[arm]
    for panel,count in zip('ABCDE',(2400,1800,3600,2000,1000)):
        report=read(STAGE/f'PANEL_{panel}.json')
        if report['BO3']!=count or not report['zero_protocol_failures']:raise ValueError('Need all five panels')
    parent=PRIOR/'submission.tar.gz'
    receipt=read(PRIOR/'KAGGLE_SUBMISSION_RECEIPT.json')
    if receipt['submission_id']!=59733136 or sha(parent.read_bytes())!=receipt['archive']['sha256']:
        raise ValueError('Unverified original DM4 submission')
    files,manifest=verified_member_map(parent)
    if not {'main.py','deck.csv','agent-spec.json','bundle/deck.csv','bundle/model.pt'}<=files.keys() or 'energy_rule.py' in files or manifest['energy_rule_enabled']:
        raise ValueError('Only a pure incumbent deployment entry is permitted')
    folder=ROOT/'agents/learned'/origin
    endpoint=read(folder/'spec.json');model=(folder/'model.pt').read_bytes();deck=(folder/'deck.csv').read_bytes()
    cards=sorted(map(int,deck.decode('utf-8-sig').split()))
    proof=read(STAGE/('PPO_RESULT_'+endpoint['lineage']['branch']+'.json'))
    if (len(cards)!=60 or sha(json.dumps(cards,separators=(',',':')).encode())!=D1 or deck!=files['deck.csv']
        or sha(model)!=endpoint['model_sha256'] or sha(model)!=proof['endpoint']['sha256']
        or not endpoint['pure_actor'] or endpoint['id']!=arm or not proof['complete']):
        raise ValueError('Selected endpoint or D1 differs')
    spec=json.loads(files['agent-spec.json'])
    spec.update(id=arm,path='bundle',model_sha256=sha(model),exact_deck_sha256=D1)
    files.update({'bundle/model.pt':model,'agent-spec.json':blob(spec),'bundle/spec.json':blob(spec)})
    status='RECOMMENDATION_CONDITIONAL_ON_VALIDATION' if selection['passes_scientific_gates'] else 'NOT_PROMOTED'
    files['bundle/PB2-scientific-provenance.json']=blob(dict(role=arm,model_sha256=sha(model),deck=D1,
        training_run_id=endpoint['training_run_id'],version=endpoint['checkpoint_version'],parent=endpoint['parent_run'],
        effective_unique=endpoint['stage_effective_unique'],BO3=endpoint['stage_BO3'],PPO_updates=endpoint['stage_PPO_updates'],
        selection_sha256=sha((STAGE/'CANDIDATE_SELECTION.json').read_bytes()),promotion_status=status,Kaggle_uploads=0))
    manifest.update(marker=STAGE.name,role=arm,label=arm,reviewed_base_archive_sha256=receipt['archive']['sha256'],
                    scope='local validation only',energy_rule_enabled=False,model_sha256=sha(model),exact_deck_sha256=D1,
                    deck_sha256=sha(deck),promotion_status=status,Kaggle_uploads=0,
                    files={name:sha(value) for name,value in sorted(files.items()) if name!='package-manifest.json'})
    files['package-manifest.json']=blob(manifest)
    return files
def freeze():
    requested=members()
    target=HERE/'submission.tar.gz'
    if not target.exists():
        with target.open('xb') as raw:
            with gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as zipped:
                with tarfile.open(fileobj=zipped,mode='w') as output:
                    for name,value in sorted(requested.items()):
                        item=tarfile.TarInfo(name);item.size=len(value);item.mode=0o644
                        output.addfile(item,io.BytesIO(value))
    actual,_=verified_member_map(target)
    if actual!=requested or not 0<target.stat().st_size<CAP_BYTES:raise ValueError('Invalid or different archive')
    sidecar=HERE/'package-manifest.json'
    if not sidecar.exists():
        with sidecar.open('xb') as stream:stream.write(requested[sidecar.name])
    if sidecar.read_bytes()!=requested[sidecar.name]:raise ValueError('Manifest differs')
    return target
if __name__=='__main__':print(freeze())
