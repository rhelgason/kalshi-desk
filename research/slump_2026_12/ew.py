import pickle,pandas as pd,numpy as np
from rs import tab; from cs import first
import os; T=os.environ.get('SLUMP_DIR','data/slump')+'/'
R=pickle.load(open(T+'rep_old.pkl','rb'))
def series(lo):
    o=tab(R,'live' if lo<.95 else 'p95'); o['r']=o.pnl/o.cost; o['day']=pd.to_datetime(o.close,unit='s').dt.date
    d=pd.read_pickle(T+'cr.pkl'); d['r']=np.where(d.won,1/d.px-1,-1.); d['day']=pd.to_datetime(d.close,unit='s').dt.date
    n=first(d[d.strict&(d.odds>=d.px)&(d.px>max(lo,.92))&(d.px<.996)&(d.coin!='BTC')])
    a=pd.concat([o[['day','r']],n[['day','r']]]); return a.groupby('day').r.agg(['sum','size'])
for lo in (.92,.95):
    g=series(lo); mu=g['sum'].rolling(28,min_periods=14).sum()/g['size'].rolling(28,min_periods=14).sum(); mu=mu.shift(1)
    x=0.02*g['sum']   # 2% a bet, day growth
    print('floor',lo,'days',len(g)); wk=(g['sum'].rolling(28).sum()/g['size'].rolling(28).sum()*100).iloc[27::14].round(2); print('  trailing 28-day edge:',dict(zip(map(str,wk.index),wk)))
    for nm,m in {'always full':pd.Series(1.,g.index),'half size':pd.Series(.5,g.index),'scale by trailing edge':(mu/.015).clip(0,1).fillna(1),'stop when trailing<0':(mu>0).astype(float).where(mu.notna(),1),'stop when trailing<0.5c':(mu>.005).astype(float).where(mu.notna(),1)}.items():
        y=np.log1p((m*x).clip(-.9)); c=y.cumsum(); print(f"  {nm:26s} growth x{np.exp(c.iloc[-1]):.2f}  worst drop {100*(1-np.exp((c-c.cummax()).min())):.0f}%  since Nov 4 x{np.exp(y[pd.to_datetime(y.index)>='2026-11-04'].sum()):.2f} avg size {m.mean():.2f}")
