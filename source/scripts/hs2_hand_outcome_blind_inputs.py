"""Keep the common encoder; attach public play-order metadata to blind frames."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from scripts import hs2_hand_outcome_features as base


def features(predictor, frames, episode):
    x,h,rows=original(predictor,frames,episode)
    for (actor,_,_,_,_),row in zip(frames,rows,strict=True):
        row['is_first_player']=actor['seat']==actor['observation']['current']['firstPlayer']
    return x,h,rows


if __name__=='__main__':
    original=base.features
    base.features=features
    base.run(Path(sys.argv[1]).resolve())
