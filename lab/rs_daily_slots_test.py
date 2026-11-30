import pandas as pd, numpy as np, math, sys, json
A = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else "signals_rs_daily.csv", parse_dates=["t_sig","t_in","t_out"])
def acct(B, slots, start=None, end=None):
    """slots trades at once, 0.5% risk each, max 50% per position, total cost <= account (no margin).
    P&L is booked at exit; sizing uses the account after closed trades."""
    eq=1000.0; open_=[]; done=[]; peak=eq; dd=0
    if start is not None: B=B[(B.t_in>=start)&(B.t_in<end)]
    for t in B.itertuples():
        for x in [x for x in open_ if x[0] < t.t_in]:
            eq += x[2]; open_.remove(x); peak=max(peak,eq); dd=max(dd,(peak-eq)/peak)
        if len(open_)>=slots: continue
        used=sum(x[1] for x in open_)
        sh=math.floor(min(eq*0.005/t.rps, eq*0.5/t.entry, max(eq-used,0)/t.entry))
        if sh<1: continue
        p=sh*(t.exit-t.entry); open_.append((t.t_out, sh*t.entry, p)); done.append(p)
    for x in open_: eq+=x[2]
    d=np.array(done); return eq-1000, len(d), dd*100
rng=np.random.default_rng(1); out={}
wins=[(pd.Timestamp(f"{y}-{m:02d}-01"), pd.Timestamp(f"{y}-{m:02d}-01")+pd.DateOffset(months=6)) for y in (2023,2024,2025,2026) for m in (1,7)]
for slots in (1,2,3,5):
    S=A.sort_values(["t_in","strength"],ascending=[True,False]); st=acct(S,slots)
    runs=[]; wr=[]
    for k in range(200):
        R=A.assign(r=rng.random(len(A))).sort_values(["t_in","r"]); runs.append(acct(R,slots))
        wr.append([acct(R,slots,a,b)[0] for a,b in wins])
    p=np.array([r[0] for r in runs]); n=np.array([r[1] for r in runs]); dd=np.array([r[2] for r in runs]); wr=np.array(wr)
    out[slots]=dict(strongest_pick=dict(pnl=round(st[0]),trades=st[1],max_dd=round(st[2],1)),
        random_pick=dict(median_pnl=round(np.median(p)),p10=round(np.percentile(p,10)),p90=round(np.percentile(p,90)),
            profitable_pct=round((p>0).mean()*100),median_trades=int(np.median(n)),median_max_dd=round(np.median(dd),1)),
        six_month_median_pnl={f"{a:%Y-%m}":round(float(np.median(wr[:,i]))) for i,(a,b) in enumerate(wins)})
    print(slots, json.dumps(out[slots]))
json.dump(out, open("slots_rs_daily.json","w"), indent=1)
