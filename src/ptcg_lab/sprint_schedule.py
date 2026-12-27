"""Build balanced disjoint screening and confirmation schedules."""
import math


def candidate_schedule(*, first_id=0, seed_base=27010000):
    """Future suggestion only. Same public seeds across A/B, disjoint screening and confirmation."""
    if first_id < 0 or first_id % 2 or seed_base < 0:
        raise ValueError("Expected even, nonnegative first series ID")
    cursor = first_id
    result = {}
    for phase, counts in (("screen", (80, 30)), ("confirm", (300, 200))):
        cells = []
        for family, size, n in (("target", 4, counts[0]), ("guard", 6, counts[1])):
            for i in range(size):
                cells.append(dict(family=family, operator=i, first=cursor, stop=cursor+n,
                                  seed_base=seed_base, n_per_seat=n//2))
                cursor += n
        target = 4*counts[0]
        result[phase] = dict(cells=cells, series_each=target+6*counts[1],
                             target_each=target, independent_target_mde=(1.96+.842)*math.sqrt(.5/target))
    return result
