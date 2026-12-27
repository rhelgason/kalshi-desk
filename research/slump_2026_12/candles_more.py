import httpx,json,time,os,sys
from datetime import datetime
K="https://api.elections.kalshi.com/trade-api/v2"; D=os.environ.get('SLUMP_DIR','data/slump')+'/'
ts=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
h=httpx.Client(timeout=30); nxt=time.time()
def get(p,q):
    global nxt
    while 1:
        w=nxt-time.time(); nxt=max(nxt,time.time())+.2; time.sleep(max(0,w)); r=h.get(K+p,params=q)
        if r.status_code==429: time.sleep(1); continue
        r.raise_for_status(); return r.json()
g=lambda q,k: (float(q[k]) if q.get(k) is not None else None)
def run(series,span,a):
    ms=[];cur=None;pg=0
    while 1:
        d=get('/markets',dict(series_ticker=series,limit=1000,min_close_ts=a,max_close_ts=int(time.time())-1800,**({'cursor':cur} if cur else {}))); pg+=1
        ms+=[dict(ticker=m['ticker'],close=int(ts(m['close_time'])),result=m['result'],strike=m.get('floor_strike'),coin=series) for m in d['markets'] if float(m.get('volume_fp') or 0)>0]; cur=d.get('cursor')
        if not cur or not d['markets']: break
    print(series,pg,'pages',len(ms),'traded',flush=True); by={}
    for m in ms: by.setdefault(m['close'],[]).append(m)
    o=open(D+f'candles_{series}.jsonl','w'); mo=sorted(by); i=0
    while i<len(mo):
        b=[mo[i]]; 
        while i+len(b)<len(mo) and len(b)<(20 if span==900 else 1) and mo[i+len(b)]-b[0]<=20*900: b.append(mo[i+len(b)])
        al=[m for k in b for m in by[k]]
        for j in range(0,len(al),100):
            q={m['ticker']:m for m in al[j:j+100]}
            d=get('/markets/candlesticks',dict(market_tickers=','.join(q),start_ts=b[0]-span,end_ts=b[-1],period_interval=1))
            for x in d['markets']:
                m=q[x['market_ticker']]; o.write(json.dumps({**m,'c':[[m['close']-k['end_period_ts'],g(k['yes_bid'],'close_dollars'),g(k['yes_ask'],'close_dollars'),g(k['price'],'low_dollars'),g(k['price'],'high_dollars'),float(k.get('volume_fp') or 0)] for k in x['candlesticks']]})+'\n')
        i+=len(b)
    print(series,'done',flush=True)
for s in 'KXWTI15M KXNATGAS15M KXGOLD15M KXSILVER15M'.split(): run(s,900,1793500000)
run('KXBTCD',1860,1795100000)
