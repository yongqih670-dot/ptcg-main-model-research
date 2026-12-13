"""Run the standard official source collector for the attack study."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from scripts.hs4_pressure_source import main


if __name__=='__main__':
    main('HS4_attack_source')
