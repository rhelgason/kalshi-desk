"""Fresh-tape replay of the live rule at $200 bids; logs each filled window with its odds etc."""
import json,gzip,math,sys,os,pickle
from multiprocessing import Pool
import numpy as np
from px import px,T
Phi=lambda z:.5*(1+math.erf(z/math.sqrt(2)))
tick=lambda p:.001 if p>=.9 or p<=.1 else .01
def odds(coin,close,strike,at,side,ga):
    m0,v=px(coin); i=int(at//60)-m0
    if i<241 or i>len(v): return None
    c=v[i-240:i]
    if np.isnan(c).any(): return None
    r=np.diff(np.log(c)); sig=max((r**2).mean()**.5/math.sqrt(60),1e-6)*ga
    sd=sig*math.sqrt(max(close-at-60,0)+60*(61*121)/6/3600); fy=Phi(math.log(c[-1]/strike)/max(sd,1e-9))
    return fy if side=='yes' else 1-fy
def one(m,coin,margin,lo,A,B,Q,size,ga,hi=.995):
    close=m['close'];best={'yes':None,'no':None};bid=None;held=None;looked=set();fl=[];spent=0;info=None
    for t,yp,n,tk in m['t']:
        if t<close-660 or t>close-180: continue
        side,p=(('no',round(1-yp,4)) if tk=='yes' else ('yes',yp)); slot=int(t-5)//120
        if slot not in looked and A<close-t<=B and (bid is None or bid[3]<=t):
            looked.add(slot); at=slot*120+5
            for s in ('yes','no'):
                q=best[s]
                if q and lo<=q<hi and (held is None or s==held):
                    pr=round(min(q+tick(q),.999),4); o=odds(coin,close,m['strike'],at,s,ga) if margin is not None else 1.
                    if o is None or o<pr+(margin or 0): continue
                    bid=(s,pr,at+1,at+110); inf=(close-at,o)
        if bid and bid[2]<=t<=bid[3] and side==bid[0] and spent<size:
            qq=n if p<bid[1]-1e-9 else n*Q if abs(p-bid[1])<1e-9 else 0
            qq=min(qq,(size-spent)/bid[1])
            if qq>=.01: fl.append((qq,bid[1]));spent+=qq*bid[1];held=bid[0];info=info or inf
        best[side]=p
    if not fl: return None
    won=held==m['result']; got=sum(q for q,_ in fl)
    return (coin,close,held,spent,(got if won else 0)-spent,spent/got,won,info[0],info[1])
def job(a):
    path,coin,vs=a; out={k:[] for k in vs}; op=gzip.open if path.endswith('gz') else open; n=0;closes=[]
    with op(path,'rt') as f:
        for l in f:
            try: m=json.loads(l)
            except ValueError: continue
            if m.get('result') not in('yes','no') or not m.get('t') or not m.get('strike'): continue
            n+=1; closes.append(m['close'])
            for k,v in vs.items():
                r=one(m,coin,*v)
                if r: out[k].append(r)
    return path,coin,n,out,closes
V={'live':(0.,.92,300,540,.3,200,1.),'nocheck':(None,.92,300,540,.3,200,1.),'m1':(.01,.92,300,540,.3,200,1.),'m2':(.02,.92,300,540,.3,200,1.),'vol1.3':(0.,.92,300,540,.3,200,1.3),'vol1.6':(0.,.92,300,540,.3,200,1.6),'p95':(0.,.95,300,540,.3,200,1.),'p97':(0.,.97,300,540,.3,200,1.),'p92-95':(0.,.92,300,540,.3,200,1.,.95),'noqueue':(0.,.92,300,540,0.,200,1.),'live20':(0.,.92,300,540,.3,20,1.)}
if __name__=='__main__':
    D='data/'
    if sys.argv[1]=='new': J=[(T+f'tape/{c}.jsonl',c,V) for c in 'ETH SOL XRP DOGE NEAR BNB ZEC HYPE'.split()]
    else: J=[(D+f'tape62/KX{c}15M.jsonl.gz',c,V) for c in ('DOGE','SOL','XRP','ETH')]+[(D+f'tape_new/KX{c}15M.jsonl.gz',c,V) for c in ('NEAR','BNB','ZEC','HYPE')]
    with Pool(8) as p: R=p.map(job,J,chunksize=1)
    pickle.dump(R,open(T+f'rep_{sys.argv[1]}.pkl','wb')); print([(c,n,len(o['live'])) for _,c,n,o,_ in R])
