"""IBS executable check: signal from 15:50 ET price and the day range so far, market-on-close entry, next-close exit (index ETFs, minute data Dec 2023+)."""
import pandas as pd, numpy as np
C=2.5e-4; out=[]
for s in ['SPY','QQQ','IWM','DIA']:
    x=pd.read_parquet(f'data/dt/etf1/{s}.parquet'); x['et']=x.t.dt.tz_convert('America/New_York')
    x=x[(x.et.dt.time>=pd.Timestamp('09:30').time())&(x.et.dt.time<pd.Timestamp('16:00').time())]
    x['d']=x.et.dt.date; x['tm']=x.et.dt.hour*60+x.et.dt.minute
    pre=x[x.tm<15*60+50].groupby('d').agg(h=('h','max'),l=('l','min'),p=('c','last'))
    day=x.groupby('d').agg(c=('c','last'),o=('o','first'))
    g=pre.join(day).reset_index()
    g['ibs']=(g.p-g.l)/(g.h-g.l)
    g['ret']=g.c.shift(-1)/g.c-1   # MOC fill at today's close, exit at next close (MOC)
    g['ret_1550']=g.c.shift(-1)/g.p-1
    g['sym']=s; out.append(g)
G=pd.concat(out).dropna(); sig=G[G.ibs<0.2]
for lab,col in (('IBS@15:50 signal, MOC entry, next-close exit','ret'),('same, entry at 15:50 price','ret_1550')):
    for per,m in (('Dec23-Jun26',sig.d<pd.Timestamp('2026-06-25').date()),('Jun25-Nov30 26',sig.d>=pd.Timestamp('2026-06-25').date())):
        y=sig[m][col]-2*C
        print(f'{lab:45s} {per:16s} n={len(y):4d} {y.mean()*1e4:6.1f} bps t={y.mean()/y.std()*np.sqrt(len(y)):5.2f} win {(y>0).mean():.2f}')
