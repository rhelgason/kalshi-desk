import zipfile,io,csv,glob,numpy as np,os
import os; T=os.environ.get('SLUMP_DIR','data/slump')+'/'
_c={}
def px(coin):
    """minute-close array: P[m] = last price known at time (m+1)*60 ; returns dict-like (t0minute, arr)"""
    if coin in _c: return _c[coin]
    f=T+f'k1_{coin}.npy'
    if os.path.exists(f): a=np.load(f)
    else:
        L=[]
        for z in sorted(glob.glob(T+f'k1/{coin}-*.zip')):
            with zipfile.ZipFile(z) as zz:
                for r in csv.reader(io.TextIOWrapper(zz.open(zz.namelist()[0]))):
                    t=int(r[0]); t=t//1000000 if t>1e14 else t//1000
                    L.append((t//60,float(r[4])))
        a=np.array(sorted(set(L))); np.save(f,a)
    m0=int(a[0,0]); n=int(a[-1,0])-m0+1; v=np.full(n,np.nan); v[a[:,0].astype(int)-m0]=a[:,1]
    _c[coin]=(m0,v); return _c[coin]
def closes(coin,at,k):
    """last k minute closes known at time `at`"""
    m0,v=px(coin); i=int(at//60)-m0   # minute i-1 is the last finished
    if i-k<0 or i>len(v): return None
    w=v[i-k:i]; return None if np.isnan(w).any() else w
def feats(coin,at):
    w=closes(coin,at,10081)
    if w is None: return None
    r=np.diff(np.log(w)); s=lambda n: np.sqrt((r[-n:]**2).mean()*60)*100   # %/h
    return dict(v15=s(15),v1h=s(60),v4h=s(240),v24=s(1440),v7d=s(10080),m15=abs(r[-15:].sum())*100,m1h=abs(r[-60:].sum())*100,m4h=abs(r[-240:].sum())*100)
