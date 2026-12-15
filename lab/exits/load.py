import json, pandas as pd, numpy as np, pickle, os
def ld(iv, s):
    p=f'data/{iv}/{s}.json'
    if not os.path.exists(p): return None
    try: r=json.load(open(p))['chart']['result'][0]
    except Exception: return None
    if 'timestamp' not in r: return None
    q=r['indicators']['quote'][0]
    df=pd.DataFrame(dict(Open=q['open'],High=q['high'],Low=q['low'],Close=q['close'],Volume=q['volume']),
        index=pd.to_datetime(r['timestamp'],unit='s',utc=True).tz_convert('America/New_York'))
    if iv=='1d':
        adj=np.array(r['indicators']['adjclose'][0]['adjclose'],dtype=float)
        f=adj/df.Close.values
        for c in ['Open','High','Low','Close']: df[c]=df[c]*f
        df.index=df.index.normalize().tz_localize(None)
    return df.dropna(subset=['Open','Close'])
syms=[f[:-5] for f in os.listdir('data/1d')]
D={s:ld('1d',s) for s in syms}; H={s:ld('1h',s) for s in syms}
pickle.dump((D,H),open('bars.pkl','wb'))
print(sum(v is not None for v in D.values()), sum(v is not None for v in H.values()))
print(H['RIOT'].head(8)); print(H['RIOT'].index.min())
