"""Read-only native table and resident-identity collection; allocates no CUDA."""
import ctypes as C
import pathlib
import subprocess
import time
from native_frame import GPU_UUID


class Sample(C.Structure):
    _fields_ = [('pid', C.c_uint), ('timeStamp', C.c_ulonglong),
                ('smUtil', C.c_uint), ('memUtil', C.c_uint),
                ('encUtil', C.c_uint), ('decUtil', C.c_uint)]


def resident_inventory():
    result = subprocess.run(
        ['nvidia-smi', '-i', '5', '--query-compute-apps=pid,gpu_uuid,used_memory',
         '--format=csv,noheader,nounits'], capture_output=True, text=True,
        check=True, timeout=2)
    rows = []
    for line in result.stdout.splitlines():
        fields = [x.strip() for x in line.split(',')]
        if len(fields) != 3 or fields[1] != GPU_UUID:
            raise ValueError('Exact physical GPU inventory unavailable')
        pid = int(fields[0]); path = pathlib.Path('/proc') / str(pid)
        birth = int((path/'stat').read_text().rsplit(')', 1)[1].split()[19])
        identity = {'uid': path.stat().st_uid, 'start_ticks': birth,
                    'cgroup': (path/'cgroup').read_text()}
        rows.append({'pid': pid, 'GPU_uuid': fields[1],
                     'framebuffer_MiB': int(fields[2]), 'identity': identity})
    return rows


class Reader:
    def __init__(self):
        if C.sizeof(Sample) != 32:
            raise ValueError('Unexpected native process sample ABI')
        self.lib = C.CDLL('libnvidia-ml.so.1'); self.handle = C.c_void_p()
        self.lib.nvmlInit_v2.restype = C.c_int
        if self.lib.nvmlInit_v2() != 0:
            raise RuntimeError('Read-only native initialization failed')
        handle = self.lib.nvmlDeviceGetHandleByUUID
        handle.argtypes = [C.c_char_p, C.POINTER(C.c_void_p)]; handle.restype = C.c_int
        if handle(GPU_UUID.encode(), C.byref(self.handle)) != 0:
            raise RuntimeError('Frozen GPU UUID unavailable')
        self.fn = self.lib.nvmlDeviceGetProcessUtilization
        self.fn.argtypes = [C.c_void_p, C.POINTER(Sample), C.POINTER(C.c_uint), C.c_ulonglong]
        self.fn.restype = C.c_int

    def close(self):
        self.lib.nvmlShutdown()

    def capture(self, lower_unix):
        before = resident_inventory(); count = C.c_uint(0)
        began = time.time(); lower = int(lower_unix*1e6)
        size_code = self.fn(self.handle, None, C.byref(count), lower)
        allocated = count.value; code = None; records = []
        if size_code == 7 and 0 < allocated <= 4096:
            buffer = (Sample * allocated)()
            code = self.fn(self.handle, buffer, C.byref(count), lower)
            if code == 0:
                if count.value > allocated:
                    raise ValueError('Returned native count exceeds allocation')
                records = [{'pid': int(row.pid), 'timestamp_us': int(row.timeStamp),
                            'SM': int(row.smUtil), 'memory': int(row.memUtil),
                            'encoder': int(row.encUtil), 'decoder': int(row.decUtil)}
                           for row in list(buffer)[:count.value]]
        after = resident_inventory(); ended = time.time()
        return {'GPU_uuid': GPU_UUID, 'last_seen_us': lower,
                'call_started_unix': began, 'call_ended_unix': ended,
                'size_returncode': size_code, 'allocated_count': allocated,
                'read_returncode': code, 'returned_count': count.value,
                'records': records, 'inventory_before': before,
                'inventory_after': after, 'observed_unix': ended}
