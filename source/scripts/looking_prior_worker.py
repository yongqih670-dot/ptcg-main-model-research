"""Run the original DH3 scorer with exactly one temporary prior substitution."""
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from ptcg_lab import hs4_repaired_prior
from ptcg_lab.own_looking_prior import OwnLookingPrior
from scripts.panel_response_worker import worker


if __name__=='__main__':
    with patch.object(hs4_repaired_prior,'PublicDeckPrior',OwnLookingPrior):
        worker(Path(sys.argv[1]).resolve())
