"""Explicit current paths and hashes; reject a cached old module."""
import hashlib,importlib.util,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
NAMES=['shared_gpu_policy','bounded_diagnostics','sensor_reference','window_sensor','coverage_guard','live_observation','monitor_session']
def bind_current():
    pins=json.loads((ROOT/'MODULE_SOURCE_PINS.json').read_text(encoding='utf-8'));proof={}
    for name in NAMES:
        path=ROOT/(name+'.py');digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest!=pins[name]:raise ValueError('Current source pin changed: '+name)
        if name in sys.modules:
            module=sys.modules[name]
            if Path(module.__file__).resolve()!=path:raise ImportError('Cached module source mismatch: '+name)
        else:
            spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);sys.modules[name]=module
            try:spec.loader.exec_module(module)
            except BaseException:sys.modules.pop(name,None);raise
        proof[name]={'file':str(Path(module.__file__).resolve()),'sha256':digest}
    import inspect
    if not {'publish','audit_options','worker_stdin'}<=set(inspect.signature(sys.modules['monitor_session'].run_session).parameters):raise TypeError('Current bridge signature required')
    return proof
if __name__=='__main__':print(json.dumps(bind_current()))
