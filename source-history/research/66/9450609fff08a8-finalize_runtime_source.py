from common import *
import ast
def main():
    code=(R/'remote_control.py').read_text(encoding='utf-8')
    code=code.replace("save(case/('result-'+kind+'.json'),result);return result", """if kind=='CPU' and (packet/'preflight/result.json').exists():
        pre=json.loads((packet/'preflight/result.json').read_text());result['preflight']={k:v for k,v in pre.items() if k!='samples'}
    if kind=='GPU' and (packet/'GPU-monitor/monitor-result.json').exists():
        mon=json.loads((packet/'GPU-monitor/monitor-result.json').read_text());result['monitor']={k:v for k,v in mon.items() if k not in ['samples','unknown_intervals']}
    if kind=='GPU' and (packet/'gpu-load-result.json').exists():result['load']=json.loads((packet/'gpu-load-result.json').read_text())
    save(case/('result-'+kind+'.json'),result);return result""")
    (R/'remote_control.py').write_text(code,encoding='utf-8')
    for p in R.glob('*.py'):ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
    save(R/'reports/CPU-source-review.json',{'kind':'CPU','seconds':90,'method':'Conservative complete control-chain, source syntax, bounded records/counters, packet role and forecast/archival review allowance; local post-terminal test-report NameError0.02s included; no GPU work'})
    print(json.dumps({'prepared':True,'CPU_paid':paid()['CPU']}))
if __name__=='__main__':main()
