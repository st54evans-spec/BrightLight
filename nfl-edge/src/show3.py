import sys,pickle,collections,os,pandas as pd
S=os.environ['S']; cache={}
C=['game_id','week','posteam','passer_player_name','passing_yards','pass_attempt','pass_touchdown','complete_pass','sack','rusher_player_name','rushing_yards','rush_attempt','receiver_player_name','receiving_yards','touchdown','td_team','td_player_name','game_seconds_remaining','roof','temp','wind','weekday'] 
def pbp(s):
    if s not in cache:
        try: cache[s]=pd.read_parquet(f'data/raw/pbp/{s}.parquet',columns=C)
        except Exception: cache[s]=pd.read_parquet(f'data/raw/pbp/{s}.parquet',columns=[c for c in C if c!='weekday'])
    return cache[s]
# Receivers by position: wide receivers ranked against wide receivers, the tight end on his own line.
# Slots are ordered by targets in that game, the same rule the matcher uses for WR1-3 and TE1.
_PG=None
def bypos(gid,t):
    global _PG
    if _PG is None:
        _PG=pd.read_parquet('data/processed/player_games.parquet',columns=['game_id','team','position','player_name','player_display_name','targets','receptions','receiving_yards','receiving_tds'])
        _PG=_PG[_PG.targets>0]
    x=_PG[(_PG.game_id==gid)&(_PG.team==t)].sort_values(['targets','receiving_yards'],ascending=False)
    out={}
    for pos,n in (('WR',3),('TE',2)):
        y=x[x.position==pos]
        for k in range(1,n+1):
            r=y.iloc[k-1] if len(y)>=k else None; pre=f'{pos.lower()}{k}'
            out[pre]=r.player_display_name if r is not None else None; out[pre+'ab']=r.player_name if r is not None else None
            for f,c in (('y','receiving_yards'),('n','receptions'),('t','targets'),('td','receiving_tds')):
                out[pre+f]=float(r[c] or 0) if r is not None else 0.0
    return out
def roles(gid,t):
    g=pbp(int(gid[:4])); g=g[(g.game_id==gid)]; x=g[g.posteam==t]
    p=x.groupby('passer_player_name').passing_yards.sum().sort_values()
    qb=p.index[-1] if len(p) else None
    xa=x[(x.passer_player_name==qb)&(x.pass_attempt==1)&(x.sack==0)]
    att=len(xa); ptd=int(xa.pass_touchdown.sum())
    r=x[x.rush_attempt==1].groupby('rusher_player_name').rushing_yards.agg(['sum','count']); qr=r.loc[qb,'sum'] if qb in r.index else 0
    rb=r.drop([qb] if qb is not None else [],errors='ignore').sort_values('count')
    rb1=rb.index[-1] if len(rb) else None; rb2=rb.index[-2] if len(rb)>1 else None
    c=x.groupby('receiver_player_name').agg(y=('receiving_yards','sum'),n=('complete_pass','sum')).sort_values('y')
    rbrec=c.y.get(rb1,0); rb2rec=c.y.get(rb2,0)
    c2=c.drop([x for x in (rb1,rb2) if x is not None],errors='ignore')
    tdg=g[(g.touchdown==1)&g.td_player_name.notna()&g.td_team.notna()].sort_values('game_seconds_remaining',ascending=False)
    tds=tdg[tdg.td_team==t].td_player_name.tolist()
    first=tdg.td_player_name.iloc[0] if len(tdg) else None; firstteam=tdg.td_team.iloc[0] if len(tdg) else None
    return dict(qb=qb,qp=p.iloc[-1] if len(p) else 0,qatt=att,qtd=ptd,qr=qr,rb=rb1,rr=rb['sum'].iloc[-1] if len(rb) else 0,rc=int(rb['count'].iloc[-1]) if len(rb) else 0,rbrec=rbrec,
                rb2=rb2, rb2c=int(rb['count'].iloc[-2]) if len(rb)>1 else 0, rb2r=rb['sum'].iloc[-2] if len(rb)>1 else 0, rb2rec=rb2rec,
                wr=c2.index[-1] if len(c2) else None,wy=c2.y.iloc[-1] if len(c2) else 0,wn=int(c2.n.iloc[-1]) if len(c2) else 0,
                w2=c2.index[-2] if len(c2)>1 else None,w2y=c2.y.iloc[-2] if len(c2)>1 else 0,w2n=int(c2.n.iloc[-2]) if len(c2)>1 else 0,
                w3y=c2.y.iloc[-3] if len(c2)>2 else 0, **bypos(gid,t),
                rush=x.rushing_yards.sum(),tds=tds,first=first,firstteam=firstteam,wk=int(g.week.iloc[0]),roof=g.roof.iloc[0],temp=g.temp.iloc[0],wind=g.wind.iloc[0])
gid=sys.argv[1]
d=pickle.load(open(f'{S}/deep25_{gid}.pkl','rb')); A,H=gid.split('_')[2:4]
mc=collections.Counter(); rows=[]; notes=collections.defaultdict(list)
for i,r in enumerate(d,1):
    ra,rh=roles(r['game_id'],r['away_role']),roles(r['game_id'],r['home_role'])
    f=lambda x:f"QB {x['qb']} {x['qp']:.0f} pass ({x['qatt']} att, {x['qtd']} TD), {x['qr']:.0f} rush · RB {x['rb']} {x['rc']} for {x['rr']:.0f}, {x['rbrec']:.0f} rec · RB2 {x['rb2']} {x['rb2c']} for {x['rb2r']:.0f}, {x['rb2rec']:.0f} rec · WR1 {x['wr1']} {x['wr1n']:.0f}/{x['wr1y']:.0f} on {x['wr1t']:.0f} tgt, WR2 {x['wr2']} {x['wr2n']:.0f}/{x['wr2y']:.0f}, WR3 {x['wr3']} {x['wr3n']:.0f}/{x['wr3y']:.0f} · TE {x['te1']} {x['te1n']:.0f}/{x['te1y']:.0f} on {x['te1t']:.0f} tgt · team rush {x['rush']:.0f} · TD: {', '.join(x['tds']) or '-'}"
    print(f"{i}. {r['game_id']} wk{ra['wk']} {ra['roof']} {ra['temp']}F wind {ra['wind']}: {r['away_role']}(as {A}) {int(r['pts_a'])}-{int(r['pts_h'])} {r['home_role']}(as {H}) | {A} side {r['n_a']} ({r['pct_a']:.0%}), {H} side {r['n_h']} ({r['pct_h']:.0%}) | first TD {ra['first']} ({ra['firstteam']})")
    print(f"   {A}: {f(ra)}\n   {H}: {f(rh)}")
    rows.append(dict(gid=r['game_id'],ar=r['away_role'],hr=r['home_role'],pa=r['pts_a'],ph=r['pts_h'],pct_a=r['pct_a'],pct_h=r['pct_h'],**{'a_'+k:v for k,v in ra.items()},**{'h_'+k:v for k,v in rh.items()}))
    for s in 'ah':
        for n,v,pv,note in r['miss_'+s]: mc[(s,n,i<=10)]+=1; notes[(s,n)].append((v,pv,note))
pd.DataFrame(rows).to_pickle(f'{S}/rows25_{gid}.pkl')
print('\nTraits that missed most often (top 10 games / all 25):')
tot=collections.Counter()
for (s,n,t),c in mc.items(): tot[(s,n)]+=c
for (s,n),c in tot.most_common(22):
    v,pv,note=notes[(s,n)][0]
    print(f"  [{A if s=='a' else H} offense side] {n}: missed {mc[(s,n,True)]}/10, {c}/25 | tonight {v} vs past e.g. {pv} | {note}")
