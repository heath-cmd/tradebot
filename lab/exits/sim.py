import pickle, pandas as pd, numpy as np
D,H=pickle.load(open('bars.pkl','rb'))
A=pd.read_csv('/mnt/project-files/tradebot/lab/signals_rs_daily.csv',parse_dates=['t_sig','t_in','t_out'])
SLIP=0.0005
EMA={s:d.Close.ewm(span=20,adjust=False).mean() for s,d in D.items()}

def bars_for(s, t_in, mode):
    """Yield (day, o,h,l,c, end_of_day, below_ema) relative-price bars from t_in onward, prices as ratio to day's scale."""
    d=D[s]; e=EMA[s]; d=d.loc[t_in:]
    below=(d.Close<e.loc[d.index]).values
    if mode=='1d':
        return [(t,o,h,l,c,True,b) for (t,o,h,l,c),b in zip(d[['Open','High','Low','Close']].itertuples(), below)]
    h=H.get(s)
    if h is None: return None
    hh=h.loc[str(t_in.date()):]
    if len(hh)==0 or hh.index[0].normalize().tz_localize(None)!=t_in: return None
    out=[]; days=hh.index.normalize().tz_localize(None)
    # scale hourly to adjusted daily using each day's close ratio
    g=hh.groupby(days)
    dd=d
    for t,b in zip(dd.index, below):
        if t not in g.groups:
            out.append((t,*dd.loc[t,['Open','High','Low','Close']].values,True,b)); continue
        x=g.get_group(t); f=dd.loc[t,'Close']/x.Close.iloc[-1]
        if not (0.8<f<1.25) : return None   # bad alignment
        n=len(x)
        for k,(o,hi,lo,c) in enumerate(x[['Open','High','Low','Close']].values*f):
            out.append((t,o,hi,lo,c,k==n-1,b if k==n-1 else False))
    return out

def run(t, bars, be=None, target=None, part=None, trail=None, trail_on=0.0, giveback=None):
    """be: move stop to entry once up be R. target: sell all at +target R. part=(frac, R): sell frac at R, then stop to entry.
    trail: k -> stop = highest high - k*ATR (ATR = rps/2), active after up trail_on R.
    giveback=(on, keep): once up 'on' R, stop = entry + keep * (best gain)."""
    entry=None; rps_ratio=t.rps/t.entry; atr_ratio=rps_ratio/2
    filled=[]; left=1.0; exit_next=False; hi=None; how=None
    for i,(day,o,h,l,c,eod,below) in enumerate(bars):
        if entry is None:
            entry=o*(1+SLIP); rps=entry*rps_ratio; stop=entry-rps; atr=entry*atr_ratio; hi=entry; tgt=entry+target*rps if target else None
            ptgt=entry+part[1]*rps if part else None
        if exit_next:
            filled.append((left,o*(1-SLIP))); left=0; how='ema'; break
        # gap at open
        if o<=stop: filled.append((left,o*(1-SLIP))); left=0; how='stop'; break
        if ptgt and left==1.0 and h>=ptgt:
            px=max(o,ptgt); filled.append((part[0],px*(1-SLIP))); left-=part[0]; stop=max(stop,entry)
        if tgt and h>=tgt and l>stop:
            filled.append((left,max(o,tgt)*(1-SLIP))); left=0; how='target'; break
        if l<=stop: filled.append((left,min(o,stop)*(1-SLIP))); left=0; how='stop'; break
        if tgt and h>=tgt: filled.append((left,max(o,tgt)*(1-SLIP))); left=0; how='target'; break
        hi=max(hi,h); gain=(hi-entry)/rps
        if be is not None and gain>=be: stop=max(stop,entry*1.001)
        if trail is not None and gain>=trail_on: stop=max(stop,hi-trail*atr)
        if giveback and gain>=giveback[0]: stop=max(stop,entry+giveback[1]*(hi-entry))
        if eod and below: exit_next=True
    if left>0: filled.append((left,bars[-1][4]*(1-SLIP))); how='open'
    px=sum(f*p for f,p in filled)
    return dict(R=(px-entry)/rps, mfe=(hi-entry)/rps, how=how, n=i, exit=px, entry=entry, rps=rps)
