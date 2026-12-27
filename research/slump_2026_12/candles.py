import httpx,json,time,os,sys
from datetime import datetime
K="https://api.elections.kalshi.com/trade-api/v2"; D=os.environ.get('SLUMP_DIR','data/slump')+'/'; T=D+'tape/'
ts=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
h=httpx.Client(timeout=30); nxt=time.time()
def get(p,q):
    global nxt
    while 1:
        w=nxt-time.time(); nxt=max(nxt,time.time())+.21; time.sleep(max(0,w)); r=h.get(K+p,params=q)
        if r.status_code==429: time.sleep(1); continue
        r.raise_for_status(); return r.json()
C='BTC ETH SOL XRP DOGE NEAR BNB ZEC HYPE'.split(); by={}
for c in C:
    f=T+f'mk_{c}.json'
    if not os.path.exists(f):
        out=[];cur=None
        while 1:
            d=get('/markets',dict(series_ticker=f'KX{c}15M',limit=1000,min_close_ts=1793500000,max_close_ts=int(time.time())-1800,**({'cursor':cur} if cur else {})))
            out+=[dict(ticker=m['ticker'],close=int(ts(m['close_time'])),result=m['result'],strike=m.get('floor_strike')) for m in d['markets']]; cur=d.get('cursor')
            if not cur or not d['markets']: break
        json.dump(out,open(f,'w'))
    for m in json.load(open(f)): by.setdefault(m['close'],[]).append({**m,'coin':c})
mo=sorted(by); o=open(D+'candles.jsonl','w'); i=0; t0=time.time(); shown=0
while i<len(mo):
    b=[mo[i]]
    while i+len(b)<len(mo) and len(b)<8 and mo[i+len(b)]-b[0]<=7*900: b.append(mo[i+len(b)])
    ms={m['ticker']:m for k in b for m in by[k]}
    d=get('/markets/candlesticks',dict(market_tickers=','.join(ms),start_ts=b[0]-900,end_ts=b[-1],period_interval=1))
    for x in d['markets']:
        m=ms[x['market_ticker']]; c=x['candlesticks']
        if not shown: print(json.dumps(c[5])[:900],flush=True); shown=1
        g=lambda q,k: (float(q[k]) if q.get(k) is not None else None)
        rows=[[m['close']-k['end_period_ts'],g(k['yes_bid'],'close_dollars'),g(k['yes_ask'],'close_dollars'),g(k['price'],'low_dollars'),g(k['price'],'high_dollars'),float(k.get('volume_fp') or 0)] for k in c]
        o.write(json.dumps({**m,'c':rows})+'\n')
    i+=len(b)
print('done',i,time.time()-t0)
