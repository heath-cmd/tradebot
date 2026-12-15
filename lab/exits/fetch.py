import pandas as pd, requests, json, sys, os, time
from concurrent.futures import ThreadPoolExecutor
A=pd.read_csv('/mnt/project-files/tradebot/lab/signals_rs_daily.csv')
syms=sorted(set(A.sym))+['SPY']
iv=sys.argv[1]; rng=sys.argv[2]
os.makedirs(f'data/{iv}',exist_ok=True)
S=requests.Session(); S.headers['User-Agent']='Mozilla/5.0'
def get(s):
    p=f'data/{iv}/{s}.json'
    if os.path.exists(p): return 1
    for k in range(3):
        try:
            r=S.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}',params=dict(interval=iv,range=rng,includePrePost='false'),timeout=30)
            if r.status_code==200: open(p,'w').write(r.text); return 1
            if r.status_code==404: return 0
        except Exception as e: pass
        time.sleep(2)
    return 0
with ThreadPoolExecutor(8) as ex: print(sum(ex.map(get,syms)),len(syms))
