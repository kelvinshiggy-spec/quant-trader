"""Stage-2 DEV checks (2x costs, 100 random-direction runs) for EVERY stage-1 ORB passer on the futures-proxy ETFs
(orb_study.main checks only the top 60 by t, which were all TSLA/AMD).  python -m qt.masterbot.orb_stage2"""
import numpy as np, pandas as pd
from qt.masterbot import data as MD, research as R
from qt.masterbot.orb_study import one, ENTRIES
G=pd.read_parquet('data/mb/orb_grid.parquet')
P=G[G.dev_pass_stage1 & G.sym.isin(['QQQ','SPY','IWM','DIA','GLD','SLV'])].sort_values('dev_t',ascending=False)
D=MD.rth('QQQ'); det=[]
for r in P.itertuples():
    feat=MD.orb_features(D,r.m); e=[k for k,v in ENTRIES.items() if v==r.entry][0]
    X2=one(r.sym,r.view,r.m,e,r.filter,r.stop,r.rr,feat,D,cost_mult=2.0); d2=X2[X2['date'].values<R.DEV_END]['R_net'].mean()
    X1=one(r.sym,r.view,r.m,e,r.filter,r.stop,r.rr,feat,D); dv=X1[X1['date'].values<R.DEV_END]['R_net'].mean()
    rd=np.array([(lambda z: z[z['date'].values<R.DEV_END]['R_net'].mean())(one(r.sym,r.view,r.m,e,r.filter,r.stop,r.rr,feat,D,rand=1,seed=s)) for s in range(100)])
    det.append(dict(sym=r.sym,m=r.m,entry=r.entry,filter=r.filter,stop=r.stop,rr=r.rr,dev_n=r.dev_n,dev_meanR=r.dev_meanR,dev_t=r.dev_t,bh_q=r.bh_q,
        neighbour_median_dev_R=r.neighbour_median_dev_R,dev_meanR_2x=float(d2),rand_dev_meanR_mean=float(rd.mean()),rand_dev_meanR_p95=float(np.quantile(rd,0.95)),
        rand_p=float((rd>=dv).mean()),conf_n=r.conf_n,conf_meanR=r.conf_meanR,conf_t=r.conf_t,conf_pf=r.conf_pf,dev_pass=bool(d2>0 and (rd>=dv).mean()<0.05)))
T=pd.DataFrame(det); T.to_csv('data/mb/orb_dev_passers_index.csv',index=False)
print(T[['m','entry','filter','stop','rr','dev_meanR','dev_t','dev_meanR_2x','rand_dev_meanR_mean','rand_p','conf_meanR','conf_t','dev_pass']].to_string())
