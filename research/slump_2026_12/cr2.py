import json,sys,pandas as pd,numpy as np
from px import T,feats
from rep import tick
from cs import st
def load(series,lefts,every):
    out=[]
    for l in open(T+f'candles_{series}.jsonl'):
        try: m=json.loads(l)
        except ValueError: continue
        if m['result'] not in('yes','no'): continue
        c={r[0]:r for r in m['c']}; done=False
        for left in (lefts(m['close'])):
            if done: break
            r=c.get(left); f1=c.get(left-60); f2=c.get(left-120)
            if not r or r[1] is None or r[2] is None: continue
            for s in ('yes','no'):
                q=r[1] if s=='yes' else round(1-r[2],4)
                if not(.92<=q<.995): continue
                p=round(min(q+tick(q),.999),4)
                for f in (f1,f2):
                    if not f or f[5]<=0 or f[3] is None: continue
                    lo=f[3] if s=='yes' else round(1-f[4],4)
                    if lo<p-1e-9: out.append((series,m['close'],left,s,p,m['result']==s)); done=True; break
    d=pd.DataFrame(out,columns='coin close left side px won'.split()); d['r']=np.where(d.won,1/d.px-1,-1.); d['t']=pd.to_datetime(d.close,unit='s'); return d
mn=lambda cl: (480,360) if cl%120==0 else (540,420)
if __name__=='__main__':
    A=[]
    for s in 'KXWTI15M KXNATGAS15M KXGOLD15M KXSILVER15M'.split():
        d=load(s,mn,1); A.append(d); 
        for lo in (.92,.95,.97): x=d[d.px>=lo]; print(s,lo,st(x),'| since hire 11-19',st(x[x.t>='2026-11-19']))
    a=pd.concat(A); a=a[(a.px>=.97)]; print('all 4, 97c+',st(a)); a=pd.concat(A); print('all 4, 95c+',st(a[a.px>=.95]))
    try:
        d=load('KXBTCD',lambda cl:range(1740,119,-120),1)
    except FileNotFoundError: sys.exit()
    F=[feats('BTC',t) or {} for t in d.close-d.left+1]; d=pd.concat([d,pd.DataFrame(F)],axis=1)
    print('HAZEL',d.t.min(),d.t.max(),st(d)); calm=(d.v1h<=.6)&(d.m15<=.6)&(d.m4h<=2); print(' guard allows',st(d[calm]),'| guard skips',st(d[~calm]))
    for lo in (.95,.97): print(' px>=',lo,st(d[(d.px>=lo)]),'| guarded',st(d[(d.px>=lo)&calm]))
    d['wk']=d.t.dt.to_period('W').astype(str); [print('  ',k,st(g),'| guarded',st(g[calm[g.index]])) for k,g in d.groupby('wk')]
