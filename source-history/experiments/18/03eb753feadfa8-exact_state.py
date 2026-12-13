import numpy as np
import torch

def exact_state(left, right):
    counts = {'torch_tensors': 0, 'numpy_arrays': 0, 'scalar_leaves': 0, 'tensor_bytes': 0}
    forward = {}
    reverse = {}

    def check(a, b, path):
        if type(a) is not type(b):
            raise ValueError('Restored state type differs at ' + path)
        if isinstance(a, torch.Tensor):
            if (a.device.type, b.device.type) != ('cpu', 'cpu') or a.dtype != b.dtype or a.shape != b.shape or (a.stride() != b.stride()) or (a.storage_offset() != b.storage_offset()) or (not torch.equal(a, b)):
                raise ValueError('Restored tensor differs at ' + path)
            sa = a.untyped_storage()
            sb = b.untyped_storage()
            if sa.nbytes():
                pa = sa.data_ptr()
                pb = sb.data_ptr()
                if forward.get(pa, pb) != pb or reverse.get(pb, pa) != pa:
                    raise ValueError('Restored storage alias differs at ' + path)
                forward[pa] = pb
                reverse[pb] = pa
            counts['torch_tensors'] += 1
            counts['tensor_bytes'] += a.numel() * a.element_size()
        elif isinstance(a, np.ndarray):
            if a.dtype != b.dtype or a.shape != b.shape or (not np.array_equal(a, b)):
                raise ValueError('Restored NumPy state differs at ' + path)
            counts['numpy_arrays'] += 1
        elif isinstance(a, dict):
            if list(a) != list(b):
                raise ValueError('Restored state keys/order differ at ' + path)
            for k in a:
                check(a[k], b[k], path + '/' + str(k))
            if hasattr(a, '_metadata'):
                if not hasattr(b, '_metadata'):
                    raise ValueError('Model metadata missing')
                check(a._metadata, b._metadata, path + '/_metadata')
        elif isinstance(a, (tuple, list)):
            if len(a) != len(b):
                raise ValueError('Restored sequence length differs at ' + path)
            for i, (x, y) in enumerate(zip(a, b)):
                check(x, y, path + '/' + str(i))
        else:
            if a != b:
                raise ValueError('Restored scalar differs at ' + path)
            counts['scalar_leaves'] += 1
    check(left, right, 'checkpoint')
    counts['distinct_nonempty_tensor_storages'] = len(forward)
    return counts
