"""DYN01 representation gate — FROZEN BEFORE TRAINING (protocol §4).

Metrics and thresholds below are frozen now, before any representation
training. Passing means: the model learned verifiable action information on
held-out transitions. It does NOT mean the policy is stronger.

Engineering correctness (all must hold):
  E1 alignment spot-checks: for sampled transitions, the successor observation
     differs from the pre observation exactly through the acting seat's logged
     action resolution (logs delta has no foreign playerIndex) — re-verified;
  E2 loss finite at every logged step; gradient norms finite and nonzero;
  E3 checkpoint save/resume roundtrip reproduces the loss on a fixed batch.

Action-information gate on the held-out test split (never trained):
  G1 full-model successor retrieval top-1 among 63 similar-position candidates
     >= 0.25;
  G2 shuffled-action control top-1 <= full_top1 - 0.10;
  G3 full_top1 >= 3 x max(control_top1, 1/64);
  G4 >= 5,000 test transitions evaluated.
Candidate set: same deck pair (own_deck) and same round bucket, sampled from
the test split; true-successor duplicates (identical successor fingerprint or
identical candidate observation fingerprint to the query's successor) excluded
from negatives by CONTENT fingerprint, never by game id or timestamp.
"""
import json,time
from pathlib import Path
GATE={'frozen_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
 'engineering':{'E1_alignment_respotcheck':True,'E2_finite_loss_and_grads':True,'E3_resume_roundtrip':True},
 'action_information':{
    'metric':'successor retrieval top-1 among 63 similar-position candidates (cosine on predicted vs frozen-trunk successor representations)',
    'control':'same candidates, query built with a randomly shuffled action',
    'thresholds':{'G1_full_top1_min':0.25,'G2_margin_min':0.10,'G3_ratio_min':3.0,'G4_min_test_transitions':5000},
    'candidates':'same own_deck pair and round bucket; fingerprint-equal successors excluded from negatives (content-based)'},
 'train':{'cap_samples':20000,'split':'episode-group 80/10/10 via group_split','optimizer':'AdamW lr 3e-4, batch 512, 6 epochs, cosine',
   'loss':'InfoNCE temperature 0.1 over candidate set (1 positive + 63 negatives)',
   'frozen_target':'successor representation = frozen parent trunk state encoding (no gradient through targets)'},
 'pass_definition':'E1-E3 AND G1-G4 on the held-out test split; train-loss decrease alone does NOT pass',
 'note':'passing this gate only certifies verifiable action information, not policy strength'}
Path(__file__).with_name('GATE_FROZEN.json').write_text(json.dumps(GATE,indent=1,ensure_ascii=False),encoding='utf-8')
print('gate frozen:',json.dumps(GATE['action_information']['thresholds']))
