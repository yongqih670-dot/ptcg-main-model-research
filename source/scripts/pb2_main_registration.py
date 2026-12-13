"""Register immutable PB2 configurations; budget admission remains separate."""
import hashlib,json
from pathlib import Path
from ptcg_lab.io import atomic_json,read_json,sha256
from ptcg_lab.pb2_scope import AUTH
ROOT=Path(__file__).resolve().parents[1]


def register(path,config):
    path=Path(path);assert path.resolve().parent==ROOT/'configs' and not path.exists()
    assert config['forward_phase']=='PB2' and config['PB2_authorization']==AUTH
    atomic_json(path,config)
    registry_path=ROOT/'research/autonomy/PB2-approved-configurations.json';registry=read_json(registry_path)
    assert registry['authority']==AUTH
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]={'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path),'role':config['PB2_role']}
    atomic_json(registry_path,registry)
