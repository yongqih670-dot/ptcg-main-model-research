"""Reused unchanged Windows kernel cap implementation; original SHA in READ_ONLY_INPUTS."""
def kernel_limits(job, cpus, memory_max_bytes):
    """Set and read back caps on this job object, before assigning its child."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64), ('flags', wintypes.DWORD), ('min_ws', ctypes.c_size_t), ('max_ws', ctypes.c_size_t), ('active_limit', wintypes.DWORD), ('affinity', ctypes.c_size_t), ('priority', wintypes.DWORD), ('scheduling', wintypes.DWORD)]

    class IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ('ro', 'wo', 'oo', 'rb', 'wb', 'ob')]

    class Extended(ctypes.Structure):
        _fields_ = [('basic', Basic), ('io', IO), ('process_memory', ctypes.c_size_t), ('job_memory', ctypes.c_size_t), ('peak_process', ctypes.c_size_t), ('peak_job', ctypes.c_size_t)]
    if not cpus or len(cpus) > 2 or any((type(x) is not int or not 0 <= x < 64 for x in cpus)):
        raise ValueError('Local CPU affinity must contain one or two authorized available CPUs')
    mask = sum((1 << cpu for cpu in set(cpus)))
    kernel = job.kernel
    kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    info = Extended()
    if not kernel.QueryInformationJobObject(job.handle, 9, ctypes.byref(info), ctypes.sizeof(info), None):
        raise ctypes.WinError(ctypes.get_last_error())
    info.basic.flags |= 8192 | 512 | 16
    info.basic.affinity = mask
    info.job_memory = memory_max_bytes
    if not kernel.SetInformationJobObject(job.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    verified = Extended()
    if not kernel.QueryInformationJobObject(job.handle, 9, ctypes.byref(verified), ctypes.sizeof(verified), None):
        raise ctypes.WinError(ctypes.get_last_error())
    if verified.basic.flags & 8720 != 8720 or verified.basic.affinity != mask or verified.job_memory != memory_max_bytes:
        raise RuntimeError('Actual local kernel CPU/memory/lifetime caps differ')
    return {'cpu_affinity': list(cpus), 'memory_max_bytes': verified.job_memory, 'kill_on_close': True}
