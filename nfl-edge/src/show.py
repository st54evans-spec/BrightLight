import sys,pickle,collections,os,pandas as pd
S=os.environ['S']; cache={}
def pbp(s):
    if s not in cache: cache[s]=pd.read_parquet(f'data/raw/pbp/{s}.parquet',columns=['game_id','posteam','passer_player_name','passing_yards','rusher_player_name','rushing_yards','receiver_player_name','receiving_yards','touchdown','td_team','td_player_name','qtr'])
    return cache[s]
def roles(gid,t):
    g=pbp(int(gid[:4])); g=g[(g.game_id==gid)]; x=g[g.posteam==t]
    p=x.groupby('passer_player_name').passing_yards.sum().sort_values()
    qb=p.index[-1] if len(p) else None
    r=x.groupby('rusher_player_name').rushing_yards.agg(['sum','count']); qr=r.loc[qb,'sum'] if qb in r.index else 0
    rb=r.drop(qb,errors='ignore').sort_values('count')
    c=x.groupby('receiver_player_name').receiving_yards.sum().sort_values()
    tds=g[(g.touchdown==1)&(g.td_team==t)].td_player_name.tolist()
    return dict(qb=qb,qp=p.iloc[-1] if len(p) else 0,qr=qr,rb=rb.index[-1] if len(rb) else None,rr=rb['sum'].iloc[-1] if len(rb) else 0,
                wr=c.index[-1] if len(c) else None,wy=c.iloc[-1] if len(c) else 0,w2=c.index[-2] if len(c)>1 else None,w2y=c.iloc[-2] if len(c)>1 else 0,
                rush=x.rushing_yards.sum(),tds=tds)
for gid in sys.argv[1:]:
    d=pickle.load(open(f'{S}/deep_{gid}.pkl','rb')); A,H=gid.split('_')[2:4]
    print(f'\n######## {gid}  ({len(d)} all-4-sides matches; sides = traits matched/available)')
    mc=collections.Counter(); rows=[]
    for r in d:
        ra,rh=roles(r['game_id'],r['away_role']),roles(r['game_id'],r['home_role'])
        f=lambda x:f"QB {x['qb']} {x['qp']:.0f}p/{x['qr']:.0f}r · RB {x['rb']} {x['rr']:.0f} · top rec {x['wr']} {x['wy']:.0f}, {x['w2']} {x['w2y']:.0f} · rush {x['rush']:.0f} · TD: {', '.join(x['tds']) or '-'}"
        print(f"{r['game_id']}: {r['away_role']}(as {A}) {int(r['pts_a'])}-{int(r['pts_h'])} {r['home_role']}(as {H}) | {A} {r['n_a']}, {H} {r['n_h']}")
        print(f"   {A}: {f(ra)}\n   {H}: {f(rh)}")
        rows.append(dict(pa=r['pts_a'],ph=r['pts_h'],**{'a_'+k:v for k,v in ra.items()},**{'h_'+k:v for k,v in rh.items()}))
        for s in 'ah':
            for n,v,pv,note in r['miss_'+s]: mc[(s,n)]+=1
    pd.DataFrame(rows).to_pickle(f'{S}/rows_{gid}.pkl')
    print(' traits that missed in all/most of the 10:',', '.join(f"[{A if s=='a' else H} side] {n} {c}/10" for (s,n),c in mc.most_common(8)))
