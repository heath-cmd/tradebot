from sim import *
import sys, json
mode=sys.argv[1]
V={'current':{},
 'breakeven@1R':dict(be=1),'breakeven@0.5R':dict(be=0.5),'breakeven@2R':dict(be=2),
 'target 1R':dict(target=1),'target 2R':dict(target=2),'target 3R':dict(target=3),'target 5R':dict(target=5),
 'half@1R+BE':dict(part=(0.5,1)),'half@2R+BE':dict(part=(0.5,2)),'third@1R+BE':dict(part=(1/3,1)),
 'trail 2ATR':dict(trail=2),'trail 3ATR':dict(trail=3),'trail 4ATR':dict(trail=4),
 'trail 1ATR after +1R':dict(trail=1,trail_on=1),'trail 2ATR after +1R':dict(trail=2,trail_on=1),
 'keep half of best gain after +1R':dict(giveback=(1,0.5)),'keep half after +0.5R':dict(giveback=(0.5,0.5)),
 'keep 70% after +2R':dict(giveback=(2,0.7)),
}
rows=[]
for t in A.itertuples():
    if t.sym not in D: continue
    b=bars_for(t.sym,t.t_in,mode)
    if not b: continue
    for k,kw in V.items():
        r=run(t,b,**kw); r.update(v=k,sym=t.sym,t_in=t.t_in,i=t.Index); rows.append(r)
R=pd.DataFrame(rows); R.to_pickle(f'res_{mode}.pkl')
print(R[R.v=='current'].shape)
