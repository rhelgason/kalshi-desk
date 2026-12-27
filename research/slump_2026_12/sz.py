import pandas as pd,numpy as np
from cs import first,st; from cr2 import load,mn
import os; T=os.environ.get('SLUMP_DIR','data/slump')+'/'
d=pd.read_pickle(T+'cr.pkl'); d['r']=np.where(d.won,1/d.px-1,-1.); d['t']=pd.to_datetime(d.close,unit='s')
b=d[d.strict&(d.odds>=d.px)&(d.px<.996)&(d.coin!='HYPE')]
now=first(b[(b.px>.92)&~b.coin.isin(['SOL','DOGE'])]); cm=pd.concat([load(s,mn,1) for s in ('KXWTI15M','KXNATGAS15M')])
A=pd.concat([now,cm[cm.px>=.97]]); B=pd.concat([first(b[b.px>=.95]),cm[cm.px>=.95]]); C=pd.concat([first(b[(b.px>=.95)&~b.coin.isin(['SOL','DOGE','ZEC'])]),cm[cm.px>=.95]])
rng=np.random.default_rng(1)
def sim(x,share,cap,adj,days=180,n=1500):
    x=x.assign(r=x.r-x.r.mean()+adj/100) if adj is not None else x
    x=x.assign(day=x.t.dt.date); g=x.groupby(['day','close']).r.agg(['sum','size']); f=np.minimum(share,cap/g['size']); g['g']=np.log1p(np.maximum(f*g['sum'],-.95))
    D=[y.g.values for _,y in g.groupby(level=0)]; L=[(v.sum(),np.minimum.accumulate(np.cumsum(v)).min() if len(v) else 0) for v in D]; s=np.array([l[0] for l in L])
    P=rng.integers(0,len(D),(n,days)); c=np.cumsum(s[P],1); pk=np.maximum.accumulate(np.maximum(c,0),1); dd=1-np.exp((c-pk).min(1)); e=np.exp(c[:,-1])
    return f"x{np.median(e):5.2f} p10 x{np.quantile(e,.1):4.2f} lose {100*(e<1).mean():3.0f}% drop {100*np.median(dd):3.0f}%"
for nm,x in (('current roster+prices',A),('95c+, all 8 coins+oil+gas',B),('95c+, minus benched',C)): print(nm,st(x),'per day',round(len(x)/x.t.dt.date.nunique(),1))
print('6 months, median multiple / 1-in-10 bad / chance of losing / typical worst drop (no size limits, no deposits)')
for nm,x,adjs in (('current',A,(None,.25,0)),('95c+ all',B,(None,.5,.25,0))):
    for a in adjs:
        print(nm,'edge as measured' if a is None else f'if edge is really {a:+.2f}c')
        for sh,cp in ((.08,.16),(.04,.16),(.04,.08),(.02,.08),(.02,.04),(.01,.04)): print(f'    bet {100*sh:.0f}% cap {100*cp:.0f}%: ',sim(x,sh,cp,a))
