"""Old-source coverage, BO3 leverage and sample-size projections for the tightened guard."""
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
from scipy.special import expit
from scipy.stats import norm

from ptcg_lab.io import read_json
from scripts.hs4_register import verify
from scripts.pb2_d_rule_worker import load_gzip


def pre_root_features(view):
    c=view['current']; seat=c['yourIndex']; p=c['players']; own,opp=p[seat],p[1-seat]
    return [float(c['round']==3),float(own['win']-opp['win']),
            (len(opp['prize'])-len(own['prize']))/3, min(c['turn'],20)/10, len(own['prize'])/6]


def old_roots(roster):
    out=[]
    for case in roster['cases']:
        root,=case['roots']; t=case['task']; seat=t['seat']
        series=read_json(verify(case['series'])); replay=load_gzip(verify(case['source']))
        view=replay['steps'][root['root_step']][seat]['observation']; c=view['current']
        out.append({'id':t['id'],'opponent':t['opponent'],'seat':seat,'round':c['round'],'turn':c['turn'],
                    'own_prior_wins':c['players'][seat]['win'],'other_prior_wins':c['players'][1-seat]['win'],
                    'own_remaining_prizes':len(c['players'][seat]['prize']),
                    'other_remaining_prizes':len(c['players'][1-seat]['prize']),
                    'strict_win':int(series['result']=='win'),'features':pre_root_features(view)})
    return out


def ridge_logit(X,y,lam=3.):
    a=np.column_stack((np.ones(len(X)),X)); beta=np.zeros(a.shape[1]); reg=np.eye(a.shape[1])*lam; reg[0,0]=0.
    for _ in range(30):
        p=expit(a@beta); grad=a.T@(p-y)+reg@beta
        beta-=np.linalg.solve((a.T*(p*(1-p)))@a+reg,grad)
    return beta


def sizing(roster,heldout,prior_result,older_cpu):
    roots=old_roots(roster); total=sum(x['sources'] for x in roster['covered_source_cells'])
    if (total,len(roots))!=(5600,156): raise ValueError('Power planning requires the sealed first-root D holdout')
    q=len(roots)/total; y=np.array([r['strict_win'] for r in roots]); win=y.mean()
    X=np.array([r['features'] for r in roots]); group=np.array([(r['id']*104729)%5 for r in roots])
    pred=np.zeros(len(y))
    for i in range(5):
        keep=group!=i; b=ridge_logit(X[keep],y[keep]); pred[~keep]=expit(b[0]+X[~keep]@b[1:])
    coef=ridge_logit(X,y)
    cell_res=defaultdict(list); prior_counts=Counter()
    for row,fit in zip(roots,pred,strict=True):
        row['cross_fitted_win_probability']=float(fit)
        cell_res[row['opponent'],row['seat']].append((row['strict_win']-fit)**2)
        prior_counts[row['round'],row['own_prior_wins'],row['other_prior_wins']]+=1
    cv_mse=float(np.mean((y-pred)**2)); unadjusted=float(win*(1-win)); use_adjustment=cv_mse<unadjusted
    variance=min(cv_mse,unadjusted)
    # The BO3 conversion is a sizing scenario only. The official formal run
    # observes actual round/reset paths and supplies the full-series endpoint.
    next_win=.62
    leverage=[]
    for row in roots:
        if row['round']==1: factor=2*next_win*(1-next_win)
        elif row['round']==3: factor=1.
        elif row['own_prior_wins']>row['other_prior_wins']: factor=1-next_win
        else: factor=next_win
        leverage.append(factor)
    lever=float(np.mean(leverage)); small=heldout['terminal_gain']; historic=prior_result['arm_summary']['D']['win_rate']
    # N is the complete series count across both arms.
    constant=(norm.ppf(.975)+norm.ppf(.8))**2
    conventional=4*historic*(1-historic)
    # Put a 15% uplift on cross-fitted residual variance for a distinct cohort.
    triggered=4*q*variance*1.15
    targets={}
    for key,d in (('all_small_game_gain_reaches_BO3',q*small),('pivotality_weighted_scenario',q*small*lever),
                  ('one_tenth_point',.001),('two_tenths_point',.002)):
        targets[key]={'BO3_effect_fraction':d,'ordinary_total_at_80pct':ceil(conventional*constant/d**2/32)*32,
                      'first_trigger_adjusted_total_at_80pct':ceil(triggered*constant/d**2/32)*32}
    ci2=(1.96*np.sqrt(q*(1-q)/total))
    return {'observed_complete_BO3':total,'first_eligible_sources':len(roots),'coverage_fraction':q,
            'coverage_CI95_normal_for_sizing':[max(0.,q-ci2),min(1.,q+ci2)],'source_cells':roster['covered_source_cells'],
            'bare_D_full_series_win_given_hit':float(win),'bare_D_overall_win':historic,'heldout_small_game_gain':small,
            'first_root_game_score_groups':[{'round':r,'prior_own':a,'prior_other':b,'n':n} for (r,a,b),n in sorted(prior_counts.items())],
            'modeled_pivotality_for_sizing_only':lever,'assumed_other_single_game_win_for_pivotality':next_win,
            'trigger_modeled_variance_multiplier':triggered,'ordinary_variance_multiplier':conventional,
            'cross_fitted_trigger_win_MSE':cv_mse,'constant_trigger_win_variance':unadjusted,
            'prognostic_model':{'kind':'fixed public ridge logit' if use_adjustment else 'fixed trigger-cohort constant',
                'weights':coef.tolist() if use_adjustment else None,'constant':float(win)},
            'sample_sizes':targets,'old_cpu_wall_seconds_per_complete_BO3':older_cpu,'flagged_old_sources':roots}
