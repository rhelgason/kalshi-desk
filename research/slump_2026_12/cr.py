"""Candle replay of the live rule on every 15-min coin window since Nov 4. One row per possible bid (look), with whether a sale came through it."""
import json,math,numpy as np,pandas as pd,pickle
from multiprocessing import Pool
from px import px,T,feats
from rep import odds,tick
def job(coin):
    out=[]
    for l in open(T+'candles.jsonl'):
        if f'"coin": "{coin}"' not in l: continue
        m=json.loads(l)
        if m['result'] not in('yes','no') or not m['strike']: continue
        cl=m['close']; c={r[0]:r for r in m['c']}; held=None
        for left in ((480,360) if cl%120==0 else (540,420)):
            r=c.get(left); f1=c.get(left-60); f2=c.get(left-120)
            if not r or r[1] is None or r[2] is None: continue
            for s in ('yes','no'):
                q=r[1] if s=='yes' else round(1-r[2],4); ask=r[2] if s=='yes' else round(1-r[1],4)
                if not (.88<=q<.995): continue
                p=round(min(q+tick(q),.999),4); strict=loose=False
                for f in (f1,f2):
                    if not f or f[5]<=0 or f[3] is None: continue
                    lo=f[3] if s=='yes' else round(1-f[4],4)
                    strict|=lo<p-1e-9; loose|=lo<=p+1e-9
                o=odds(coin,cl,m['strike'],cl-left+1,s,1.)
                out.append((coin,cl,left,s,p,ask,strict,loose,o,m['result']==s,sum(x[5] for x in m['c'] if x[0]>=left)))
    d=pd.DataFrame(out,columns='coin close left side px ask strict loose odds won vol'.split())
    F=[]
    for t in d.close-d.left+1:
        a=feats(coin,t) or {}; b=feats('BTC',t) or {}; F.append({**a,'btc_v1h':b.get('v1h'),'btc_v7d':b.get('v7d'),'btc_m1h':b.get('m1h'),'btc_m4h':b.get('m4h')})
    return pd.concat([d,pd.DataFrame(F)],axis=1)
if __name__=='__main__':
    with Pool(9) as p: d=pd.concat(p.map(job,'BTC ETH SOL XRP DOGE NEAR BNB ZEC HYPE'.split(),chunksize=1))
    d.reset_index(drop=True).to_pickle(T+'cr.pkl'); print(len(d))
