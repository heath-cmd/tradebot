import pandas as pd, numpy as np, math, sys
A=pd.read_csv('/mnt/project-files/tradebot/lab/signals_rs_daily.csv',parse_dates=['t_sig','t_in','t_out'])
from sim import D
R=pd.read_pickle(sys.argv[1]); vs=sys.argv[2].split('|') if len(sys.argv)>2 else R.v.unique()
def t_out(r):
    idx=D[r.sym].loc[r.t_in:].index; return idx[min(r.n,len(idx)-1)]
def acct(B, slots=5):
    eq=1000.0; op=[]
    for t in B.itertuples():
        for x in [x for x in op if x[0]<t.t_in]: eq+=x[2]; op.remove(x)
        if len(op)>=slots: continue
        used=sum(x[1] for x in op)
        sh=math.floor(min(eq*0.005/t.rps, eq*0.5/t.entry, max(eq-used,0)/t.entry))
        if sh<1: continue
        op.append((t.to, sh*t.entry, sh*(t.exit-t.entry)))
    return eq+sum(x[2] for x in op)-1000
rng=np.random.default_rng(1); rnd=[rng.random(len(R[R.v=='current'])+50) for _ in range(100)]
for v in vs:
    B=R[R.v==v].copy()
    if 'to' not in B: B['to']=[t_out(r) for r in B.itertuples()]
    B=B.reset_index(drop=True)
    p=[acct(B.assign(r=rr[:len(B)]).sort_values(['t_in','r'])) for rr in rnd]
    yr=B.groupby(B.t_in.dt.year).R.mean().round(2).to_dict()
    print(f'{v:34s} avgR {B.R.mean():.3f}  win {(B.R>0).mean()*100:4.1f}%  5slot $1000 median {np.median(p):+6.0f}  profitable {np.mean(np.array(p)>0)*100:3.0f}%  byyear {yr}',flush=True)
