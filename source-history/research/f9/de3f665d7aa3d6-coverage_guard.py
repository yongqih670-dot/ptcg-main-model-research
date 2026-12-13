"""Conservative99% acceptance: uncertainty extends back to last good reading."""
from window_sensor import metrics
def strict_metrics(samples,unknown,began,ended):
    expanded=[]
    for interval in unknown:
        prior=[s['observed_mono'] for s in samples if s['observed_mono']<=interval['start_mono']]
        expanded.append({**interval,'start_mono':max(prior) if prior else interval['start_mono']})
    return metrics(samples,expanded,began,ended)
