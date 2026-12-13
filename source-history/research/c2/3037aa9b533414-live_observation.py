"""Same-unit first-publication bridge; never queries or refreshes old samples."""
import json,os,time
from pathlib import Path
from shared_gpu_policy import validate_foreign_sample

def publish(path,sample,unit,invocation):
    value={'schema':1,'unit':unit,'invocation':invocation,'publisher_pid':os.getpid(),'sample':sample}
    target=Path(path);temporary=target.with_suffix('.partial')
    raw=json.dumps(value,separators=(',',':'))
    if len(raw.encode())>65536:raise ValueError('Live observation envelope')
    temporary.write_text(raw,encoding='utf-8');os.replace(temporary,target)

def read_live(path,unit,invocation,now=None,wall=None):
    path=Path(path)
    if path.is_symlink() or path.stat().st_size>65536:raise ValueError('Live observation identity/envelope')
    value=json.loads(path.read_text(encoding='utf-8'))
    if value['schema']!=1 or value['unit']!=unit or value['invocation']!=invocation or type(value['publisher_pid']) is not int or value['publisher_pid']<=0:raise ValueError('Same unit/invocation live observation required')
    sample=value['sample'];now=time.monotonic() if now is None else now;wall=time.time() if wall is None else wall
    if not 0<=now-sample['observed_mono']<=5 or not sample['observed_mono']<=sample['completed_mono']<=now:raise RuntimeError('Live observation absent, stale or future')
    validate_foreign_sample(sample,wall)
    if sample['owned_GPU_MiB']>10240:raise MemoryError('Original10GiB own GPU cap')
    for identity in sample['owned_identities'].values():
        if identity['uid']!=1005 or identity['start_ticks']<=0 or unit not in identity['cgroup'].strip().split('/'):raise ValueError('Live GPU process birth/unit differs')
    return sample
