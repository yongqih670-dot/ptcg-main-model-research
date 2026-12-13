"""Unchanged scientific worker plus a registered terminal-only state capture."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,sha256
from ptcg_lab.hs2_terminal_capture import install
from scripts import hs2_prediction_worker as worker


def main():
    parameters=read_json(sys.argv[1]);control=parameters['recovery_control']
    for binding in control['sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    assert control['CPU_acceptance']['accepted'] and control['original_timeout_and800s_alarm_unchanged']
    binding=control['CPU_acceptance']['metrics'];assert sha256(ROOT/binding['path'])==binding['sha256']
    assert read_json(ROOT/binding['path'])['accepted']
    install(worker.Publications);worker.main()


if __name__=='__main__':main()
