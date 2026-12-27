import pandas as pd,numpy as np
import os; T=os.environ.get('SLUMP_DIR','data/slump')+'/'
d=pd.read_pickle(T+'cr.pkl'); d['r']=np.where(d.won,1/d.px-1,-1.); d['t']=pd.to_datetime(d.close,unit='s'); d['wk']=d.t.dt.to_period('W').astype(str); d['edge']=d.odds-d.px
def first(x): return x.sort_values('left',ascending=False).drop_duplicates(['coin','close'])
def st(x):
    if len(x)<20: return f'n {len(x)}'
    g=x.groupby('close').r.agg(['sum','size']); r=x.r.mean(); se=((g['sum']-r*g['size'])**2).sum()**.5/len(x); return f"{100*r:+.2f}c (se {100*se:.2f} t {r/se:+.1f}) n {len(x)} win {x.won.mean():.3f} px {x.px.mean():.3f}"
if __name__=='__main__':
    b=d[(d.px>.92)&(d.px<.996)]; chk=b[b.odds>=b.px]
    print('no check, strict',st(first(b[b.strict]))); live=first(chk[chk.strict]); print('LIVE rule strict',st(live)); print('LIVE loose fill',st(first(chk[chk.loose]))); print('LIVE, if every bid filled',st(first(chk)))
    for c,g in live.groupby('coin'): print('  ',c,st(g))
    for c,g in live.groupby('wk'): print('  ',c,st(g))
    A=live.t<'2026-12-01'
    print('grid (strict): Nov | Dec')
    for nm,q in {'margin1':chk.edge>=.01,'margin2':chk.edge>=.02,'margin3':chk.edge>=.03,'p92-95':chk.px<.95,'p95+':chk.px>=.95,'p97+':chk.px>=.97,'p98+':chk.px>=.98,'left>=480':chk.left>=480,'left<480':chk.left<480}.items():
        x=first(chk[chk.strict&q]); print(f"  {nm:10s}",st(x[x.t<'2026-12-01']),'|',st(x[x.t>='2026-12-01']))
    live['btc_rel']=live.btc_v1h/live.btc_v7d; live['rel']=live.v1h/live.v7d; live['spike']=live.v15/live.v4h
    n=live.groupby('close').coin.transform('size'); live['ncoins']=n
    print('volatility quartiles: Nov | Dec')
    for f in 'v15 v1h v4h rel spike m15 m1h m4h btc_v1h btc_rel btc_m1h btc_m4h'.split():
        q=pd.qcut(live[f],4,labels=False); print(f"  {f:8s}",' '.join(f"{100*live.r[(q==i)&A].mean():+5.2f}" for i in range(4)),'|',' '.join(f"{100*live.r[(q==i)&~A].mean():+5.2f}" for i in range(4)))
    print('hour of day PT'); h=((live.t-pd.Timedelta(hours=7)).dt.hour//4); print('  ',' '.join(f"{4*i}h {100*live.r[(h==i)&A].mean():+.2f}/{100*live.r[(h==i)&~A].mean():+.2f}" for i in range(6)))
