"""Reserve checkpoint time for the actual next whole-game BC batch."""
import math

SPEC={'schema':1,'minimum_operation_reserve_seconds':90.,
      'initial_seconds_per_nonforced_decision':.25,'fixed_operation_reserve_seconds':30.,
      'observed_cost_multiplier':2.,'maximum_operation_seconds':600.}

def operation_reserve(nonforced,seconds_per_decision,maximum=600.):
    if type(nonforced) is not int or nonforced<=0:raise ValueError('Complete nonempty BC batch required')
    if not math.isfinite(seconds_per_decision) or seconds_per_decision<.25 or maximum!=600.:
        raise ValueError('BC scheduling reserve differs')
    return min(maximum,max(90.,30.+nonforced*seconds_per_decision))

def observe_rate(previous,seconds,nonforced):
    if not math.isfinite(seconds) or seconds<0:raise ValueError('Invalid measured complete batch time')
    operation_reserve(nonforced,previous)
    return max(previous,2.*seconds/nonforced)
