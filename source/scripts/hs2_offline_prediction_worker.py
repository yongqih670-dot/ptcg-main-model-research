"""Original prediction science with the user-authorized offline durability mode."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256,atomic_json
from ptcg_lab.hs2_terminal_capture import install
from ptcg_lab.hs2_offline_receipts import install_worker
from scripts import hs2_prediction_worker as worker


def main():
    p=read_json(sys.argv[1])
    for binding in p['offline_control_sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    for binding in p['training_source_hashes']:assert sha256(ROOT/binding['path'])==binding['sha256']
    install(worker.Publications);install_worker(worker,p['offline_lease'])
    original=worker.train
    def train(*args,**kwargs):
        result=original(*args,**kwargs);result.update(recovery_copy_mode='AUTHORIZED_SERVER_ONLY_OFFLINE',local_archive_pending=True,offline_lease=p['offline_lease'])
        atomic_json(ROOT/p['output_folder']/'metrics.json',result);return result
    worker.train=train;worker.main()


if __name__=='__main__':main()
