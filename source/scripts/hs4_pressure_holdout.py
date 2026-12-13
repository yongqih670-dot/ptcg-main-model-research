"""Blind validation of the frozen pressure responder on fresh replay sources."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.hs4_response_holdout import main

if __name__ == '__main__':
    main('HS4_pressure_holdout')
