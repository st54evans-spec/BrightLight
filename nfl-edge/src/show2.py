import sys,pickle,collections,os,pandas as pd
S=os.environ['S']; cache={}
def pbp(s):
    if s not in cache: cache[s]=pd.read_parquet(f'data/raw/pbp/{s}.parquet',columns=['game_id','week','posteam','passer_player_name','passing_yards','pass_attempt','sack','rusher_player_name','rushing_yards','receiver_player_name','receiving_yards','touchdown','td_team','td_player_name','qtr','game_seconds_remaining','roof','temp','wind'])
    return cache[s]
def roles(gid,t):
    g=pbp(int(gid[:4])); g=g[(g.game_id==gid)]; x=g[g.posteam==t]
    p=x.groupby('passer_player_name').passing_yards.sum().sort_values()
    qb=p.index[-1] if len(p) else None
    att=int(((x.passer_player_name==qb)&(x.pass_attempt==1)&(x.sack==0)).sum())
    r=x.groupby('rusher_player_name').rushing_yards.agg(['sum','count']); qr=r.loc[qb,'sum'] if qb in r.index else 0
    rb=r.drop(qb,errors='ignore').sort_values('count')
    rb1=rb.index[-1] if len(rb) else None
    c=x.groupby('receiver_player_name').receiving_yards.sum().sort_values()
    rbrec=c.get(rb1,0)
    c2=c.drop(rb1,errors='ignore')
    tdg=g[(g.touchdown==1)&g.td_player_name.notna()].sort_values('game_seconds_remaining',ascending=False)
    tds=tdg[tdg.td_team==t].td_player_name.tolist()
    first=tdg.td_player_name.iloc[0] if len(tdg) else None
    return dict(qb=qb,qp=p.iloc[-1] if len(p) else 0,qatt=att,qr=qr,rb=rb1,rr=rb['sum'].iloc[-1] if len(rb) else 0,rc=int(rb['count'].iloc[-1]) if len(rb) else 0,rbrec=rbrec,
                rb2=rb.index[-2] if len(rb)>1 else None, rb2c=int(rb['count'].iloc[-2]) if len(rb)>1 else 0,
                wr=c2.index[-1] if len(c2) else None,wy=c2.iloc[-1] if len(c2) else 0,w2=c2.index[-2] if len(c2)>1 else None,w2y=c2.iloc[-2] if len(c2)>1 else 0,
                rush=x.rushing_yards.sum(),tds=tds,first=first,wk=int(g.week.iloc[0]),roof=g.roof.iloc[0],temp=g.temp.iloc[0],wind=g.wind.iloc[0])
gid=sys.argv[1]
d=pickle.load(open(f'{S}/deep_{gid}.pkl','rb')); A,H=gid.split('_')[2:4]
mc=collections.Counter(); rows=[]; notes=collections.defaultdict(list)
for r in d:
    ra,rh=roles(r['game_id'],r['away_role']),roles(r['game_id'],r['home_role'])
    f=lambda x:f"QB {x['qb']} {x['qp']:.0f} pass ({x['qatt']} att), {x['qr']:.0f} rush · RB {x['rb']} {x['rc']} for {x['rr']:.0f}, {x['rbrec']:.0f} rec (RB2 {x['rb2']} {x['rb2c']} car) · rec {x['wr']} {x['wy']:.0f}, {x['w2']} {x['w2y']:.0f} · team rush {x['rush']:.0f} · TD: {', '.join(x['tds']) or '-'}"
    print(f"{r['game_id']} wk{ra['wk']} {ra['roof']} {ra['temp']}F wind {ra['wind']}: {r['away_role']}(as {A}) {int(r['pts_a'])}-{int(r['pts_h'])} {r['home_role']}(as {H}) | {A} side {r['n_a']} ({r['pct_a']:.0%}), {H} side {r['n_h']} ({r['pct_h']:.0%}) | first TD {ra['first']}")
    print(f"   {A}: {f(ra)}\n   {H}: {f(rh)}")
    rows.append(dict(gid=r['game_id'],pa=r['pts_a'],ph=r['pts_h'],**{'a_'+k:v for k,v in ra.items()},**{'h_'+k:v for k,v in rh.items()}))
    for s in 'ah':
        for n,v,pv,note in r['miss_'+s]: mc[(s,n)]+=1; notes[(s,n)].append((v,pv,note))
pd.DataFrame(rows).to_pickle(f'{S}/rows_{gid}.pkl')
print('\nTraits that missed most often:')
for (s,n),c in mc.most_common(16):
    v,pv,note=notes[(s,n)][0]
    print(f"  [{A if s=='a' else H} offense side] {n}: missed {c}/10 | tonight {v} vs past e.g. {pv} | {note}")
