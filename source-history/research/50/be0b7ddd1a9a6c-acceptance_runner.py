"""Offline-first revision adapter entry."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'interfaces'))
from controlled_adapter import main
if __name__=='__main__':main()
