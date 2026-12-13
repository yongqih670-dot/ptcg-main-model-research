"""Unchanged CPU test/search with a cooperative whole-BO3 return boundary."""
from pathlib import Path
import signal,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json
from ptcg_lab.hs2_offline_receipts import lease_value


def main():
    path=Path(sys.argv[1]);p=read_json(path);lease_value(p['offline_lease'])
    if p['case']=='HS2_test':from scripts import hs2_prediction_test_worker as worker
    else:from scripts import hs2_search_worker as worker
    original=worker.read_json
    def read(current):return p if Path(current)==path else original(current)
    def stop(*_):p['work_deadline_unix']=min(p['work_deadline_unix'],time.time())
    worker.read_json=read;signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop);worker.main()


if __name__=='__main__':main()
