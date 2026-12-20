import numpy as np, pandas as pd, sys
sys.path.insert(0,'.')
from qt.topstep import replay as R
T, days, _ = R.load(None)
idx = {d:i for i,d in enumerate(days)}
for lab,(a,b) in (("DEV",("2017-01-01","2022-12-31")),("CONF",("2023-01-01","2025-06-30"))):
  starts=[i for i,d in enumerate(days) if pd.Timestamp(a).date()<=d<=pd.Timestamp(b).date()][::5]
  for size in (1,"adaptive"):
    out=[]
    for s0 in starts:
      s=s0; att=0; fees=0
      while s < len(days)-1 and s-s0<500:
        r=R.run_eval(T,days,s,size,260); att+=1
        used=r["sessions"]; fees+=85*np.ceil(max(used,1)/21)
        if r["status"]=="PASSED": out.append((s+used-s0,att,fees,1)); break
        if r["status"]=="incomplete": out.append((None,att,fees,0)); break
        s+=used
      else: out.append((None,att,fees,0))
    O=pd.DataFrame(out,columns=["sess","att","fees","ok"])
    print(lab,size,"funded within 500 sess",round(O.ok.mean(),3),"median sessions to funded",O.sess.median(),"p75",O.sess.quantile(.75),"mean attempts",round(O.att.mean(),2),"mean fees",round(O.fees.mean()))
