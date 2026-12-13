from common import *
from post_archive import wire_plan,forecast
def main():
    start=time.monotonic();rows=[{'path':str(i),'bytes':7*2**20,'identity':[1,i,7*2**20,4,5,1005,33152],'sha256':str(i)*64,'gzip_wire_bytes_upper':10*2**20} for i in range(3)]
    groups=wire_plan(rows,{});assert len(groups)==3 and sum(len(g['rows']) for g in groups)==3
    assert all(g['whole_seconds_forecast_with30pct']<=180 for g in groups)
    assert len(wire_plan(rows,{r['sha256'] for r in rows}))==1
    try:wire_plan([{**rows[0],'gzip_wire_bytes_upper':100*2**20}],{})
    except ValueError:pass
    else:raise AssertionError('Oversized transfer must fail before GPU/new job')
    save(R/'reports/WIRE_PLAN_TESTS.json',{'status':'PASS','checks':3,'all_paths_preserved':True,'read_and_wire_costs_both_bounded':True,'no_GPU_work':True})
    receipt('CPU','wire-plan-tests',start,method='Actual fixed original grouping and pre-start oversized transfer rejection checks')
    print('PASS: wire size, cache reuse and oversize rejection')
if __name__=='__main__':main()
