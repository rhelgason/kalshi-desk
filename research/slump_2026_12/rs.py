import sys,pickle,numpy as np,pandas as pd
import os; T=os.environ.get('SLUMP_DIR','data/slump')+'/'
def tab(R,k):
    return pd.DataFrame([x for _,c,n,o,_ in R for x in o[k]],columns='coin close side cost pnl px won left odds'.split())
def st(d,flat=False):
    a=d.assign(pnl=d.pnl/d.cost,cost=1.) if flat else d
    g=a.groupby('close')[['cost','pnl']].sum(); r=g.pnl.sum()/g.cost.sum(); e=g.pnl-r*g.cost; se=(e**2).sum()**.5/g.cost.sum(); return f"{100*r:+.2f}c (se {100*se:.2f}, t {r/se:+.1f}) n {len(d)} ${d.cost.mean():.0f}/bet win {d.won.mean():.3f}"
if __name__=='__main__':
    R=pickle.load(open(T+f'rep_{sys.argv[1]}.pkl','rb')); print(sum(n for _,_,n,_,_ in R),'windows',pd.to_datetime(min(min(c) for *_,c in R),unit='s'),pd.to_datetime(max(max(c) for *_,c in R),unit='s'))
    for k in R[0][3]: d=tab(R,k); print(f"{k:8s} dollar {st(d)} | flat {st(d,1)}")
    d=tab(R,'live'); print('by coin'); [print(' ',c,st(g,1)) for c,g in d.groupby('coin')]
    d['mo']=pd.to_datetime(d.close,unit='s').dt.to_period('W'); [print(' ',c,st(g,1)) for c,g in d.groupby('mo')]
