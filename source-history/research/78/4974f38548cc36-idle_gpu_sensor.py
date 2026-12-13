"""Read-only complete compute/graphics inventory; unavailable values fail closed."""
import hashlib,pathlib,re,subprocess,time,xml.etree.ElementTree as ET
from shared_gpu_policy import GPU

def memory(text):
    if not isinstance(text,str) or not re.fullmatch(r'\d+ MiB',text.strip()):
        raise ValueError('Numeric MiB required; unavailable values are not zero')
    return int(text.strip().split()[0])

def process_identity(pid):
    path=pathlib.Path('/proc')/str(pid)
    return {'uid':path.stat().st_uid,
            'start_ticks':int((path/'stat').read_text().rsplit(')',1)[1].split()[19]),
            'cgroup':(path/'cgroup').read_text()}

def parse_xml(text,expected=None):
    expected=GPU if expected is None else expected
    if not isinstance(text,str) or not 0<len(text.encode())<=256*2**10:
        raise ValueError('Bounded complete XML response required')
    document=ET.fromstring(text);devices=document.findall('gpu')
    if document.tag!='nvidia_smi_log' or len(devices)!=1:
        raise ValueError('One exact complete GPU XML document required')
    device=devices[0]
    if (device.findtext('uuid'),device.findtext('product_name'),document.findtext('driver_version'))!=(expected['uuid'],expected['name'],expected['driver']):
        raise ValueError('Frozen UUID/model/driver differs')
    total=memory(device.findtext('fb_memory_usage/total'));free=memory(device.findtext('fb_memory_usage/free'))
    if total!=expected['total_MiB'] or free<20480 or free>total:
        raise MemoryError('Physical GPU free reserve or total differs')
    processes=device.find('processes')
    if processes is None or (processes.text or '').strip() or any(child.tag!='process_info' for child in processes):
        raise ValueError('Complete compute/graphics process inventory unavailable')
    rows=[];seen=set()
    for process in processes:
        pid=process.findtext('pid');kind=process.findtext('type')
        if not pid or not pid.isdigit() or int(pid)<=0 or pid in seen or kind not in ('C','G','C+G','M','M+C'):
            raise ValueError('Malformed, duplicate or unsupported process identity')
        seen.add(pid);rows.append({'pid':int(pid),'type':kind,'framebuffer_MiB':memory(process.findtext('used_memory'))})
    return {'processes':rows,'physical_free_MiB':free,'total_MiB':total,
            'raw_xml_sha256':hashlib.sha256(text.encode()).hexdigest()}

def capture():
    began=time.time()
    result=subprocess.run(['nvidia-smi','-q','-x','-i',str(GPU['index'])],capture_output=True,text=True,timeout=2)
    row={'capture_started_unix':began,'returncode':result.returncode,'xml':result.stdout,'stderr':result.stderr[-2000:],'identities':{},'identity_errors':{}}
    if result.returncode==0:
        # Preserve XML even if parsing or identity lookup fails, before rejection.
        try:
            parsed=parse_xml(row['xml'])
            for process in parsed['processes']:
                pid=str(process['pid'])
                try:row['identities'][pid]=process_identity(pid)
                except (FileNotFoundError,ProcessLookupError,PermissionError) as error:row['identity_errors'][pid]=type(error).__name__
        except (ValueError,MemoryError,ET.ParseError) as error:row['parse_error']=str(error)
    row['observed_unix']=time.time()
    return row

def interpret(raw,unit=None,expected=None):
    if raw['returncode']!=0 or raw.get('parse_error') or raw['identity_errors']:
        raise RuntimeError('Full process inventory or exact birth identity unavailable')
    if not 0<=raw['observed_unix']-raw['capture_started_unix']<=5:
        raise RuntimeError('Complete resource observation exceeded five seconds')
    parsed=parse_xml(raw['xml'],expected)
    if set(raw['identities'])!={str(process['pid']) for process in parsed['processes']}:
        raise ValueError('Raw process inventory and birth evidence differ')
    used=0
    for process in parsed['processes']:
        identity=raw['identities'][str(process['pid'])]
        if type(identity['uid']) is not int or identity['uid']!=1005 or type(identity['start_ticks']) is not int or identity['start_ticks']<=0:
            raise ValueError('Owned UID or birth identity invalid')
        if not unit or unit not in identity['cgroup'].strip().split('/'):
            raise RuntimeError('Foreign compute/graphics process arrived; stop only owned unit')
        used+=process['framebuffer_MiB']
    if used>10240:raise MemoryError('Original own10GiB cap exceeded')
    # These zeroes are sums over a freshly verified EMPTY FOREIGN PROCESS SET.
    # No per-process unavailable SM/memory value is read or replaced.
    return {'observed_unix':raw['observed_unix'],'supported':True,
            'SM':0,'memory':0,'framebuffer_MiB':0,'foreign_process_count':0,
            'owned_GPU_MiB':used,'owned_processes':parsed['processes'],
            'owned_identities':raw['identities'],'physical_free_MiB':parsed['physical_free_MiB'],
            'raw_xml_sha256':parsed['raw_xml_sha256'],
            'zero_basis':'Complete successful XML inventory has zero foreign compute/graphics processes; no missing-utilization imputation.'}
