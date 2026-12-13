"""Prospective admission includes the preserved readonly project copy."""
def check(writable,retained,growth,hard,physical_free,free_reserve):
    values=(writable,retained,growth,hard,physical_free,free_reserve)
    if any(type(v) is not int or v<0 for v in values):raise ValueError('Exact nonnegative capacity bytes required')
    if not 0<hard<=240*2**30 or free_reserve<20*2**30:raise ValueError('Capacity authority cannot be expanded')
    if writable+retained+growth>hard:raise OSError('Combined writable plus retained project exceeds hard cap')
    if physical_free-growth<free_reserve:raise OSError('Physical free-space reserve breached')
    return {'writable_bytes':writable,'retained_bytes':retained,'growth_bytes':growth,'hard_bytes':hard,'free_reserve_bytes':free_reserve}
