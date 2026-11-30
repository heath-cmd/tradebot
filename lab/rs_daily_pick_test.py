import pandas as pd, numpy as np, math
A = pd.read_csv(__import__("sys").argv[1] if len(__import__("sys").argv)>1 else "signals_rs_daily.csv", parse_dates=["t_sig","t_in","t_out"])
def acct(A, key, slots=1, start=None, end=None):
    eq=1000.0; open_=[]; pnl_list=[]
    B=A.sort_values(["t_in",key],ascending=[True,False])
    if start: B=B[(B.t_in>=start)&(B.t_in<end)]
    for t in B.itertuples():
        open_=[x for x in open_ if x>=t.t_in]
        if len(open_)>=slots: continue
        sh=math.floor(min(eq*0.005/t.rps, eq*0.5/t.entry))
        if sh<1: continue
        p=sh*(t.exit-t.entry); eq+=p; open_.append(t.t_out); pnl_list.append(p)
    return eq-1000, len(pnl_list)
rng=np.random.default_rng(1)
for slots in (1,2):
    res=[]
    for k in range(200):
        A["r"]=rng.random(len(A)); res.append(acct(A,"r",slots)[0])
    res=np.array(res); print(f"slots={slots} random pick: median {np.median(res):.0f}, 10th pct {np.percentile(res,10):.0f}, 90th {np.percentile(res,90):.0f}, share profitable {(res>0).mean()*100:.0f}%")
    print(f"slots={slots} strongest pick:", [round(x) for x in acct(A,"strength",slots)])
    A["neg"]=-A.strength; print(f"slots={slots} weakest-in-top-20% pick:", [round(x) for x in acct(A,"neg",slots)])
# R by year for all signals
A["y"]=A.t_in.dt.year; print(A.groupby("y").R.agg(["count","mean","median"]).round(2))
print("share of total R from top 5% signals:", round(A.R.nlargest(int(len(A)*.05)).sum()/A.R.sum(),2))
