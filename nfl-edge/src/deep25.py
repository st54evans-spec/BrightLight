import sys, os, pickle
sys.path.insert(0,'src')
import pandas as pd, numpy as np, trait_match as tm
S=os.environ['S']
G={'2026_12_NO_CIN':('NO','CIN',50,11),'2026_12_BAL_HOU':('BAL','HOU',None,None),'2026_12_NYG_IND':('NYG','IND',None,None),
 '2026_12_TEN_JAX':('TEN','JAX',66,7),'2026_12_NYJ_MIA':('NYJ','MIA',78,7),'2026_12_ATL_MIN':('ATL','MIN',None,None),
 '2026_12_NE_LAC':('NE','LAC',None,None),'2026_12_WAS_ARI':('WAS','ARI',None,None),'2026_12_SEA_SF':('SEA','SF',64,17),'2026_12_LV_CLE':('LV','CLE',48,9),'2026_12_CAR_TB':('CAR','TB',68,3),'2026_13_KC_LA':('KC','LA',None,None),
 '2026_13_DET_ATL':('DET','ATL',None,None),'2026_13_JAX_CHI':('JAX','CHI',50,13),'2026_13_CIN_CLE':('CIN','CLE',58,7),'2026_13_GB_NO':('GB','NO',None,None),
 '2026_13_SF_NYG':('SF','NYG',48,7),'2026_13_LAC_TB':('LAC','TB',81,5),'2026_13_WAS_TEN':('WAS','TEN',69,15),'2026_13_PHI_ARI':('PHI','ARI',None,None),
 '2026_13_MIA_DEN':('MIA','DEN',32,4),'2026_13_CAR_MIN':('CAR','MIN',None,None),'2026_13_BUF_NE':('BUF','NE',42,4),'2026_13_HOU_PIT':('HOU','PIT',57,12),
 '2026_13_DAL_SEA':('DAL','SEA',50,6)}
pg=pd.read_parquet('data/processed/player_games.parquet',columns=['game_id','team','player_name','position','passing_yards','rushing_yards','receiving_yards','rushing_tds','receiving_tds','carries','receptions'])
def roles(gid,team):
    x=pg[(pg.game_id==gid)&(pg.team==team)]
    if x.empty: return {}
    qb=x.sort_values('passing_yards').iloc[-1]
    rb=x[x.position=='RB'].sort_values('carries')
    wr=x[x.position=='WR'].sort_values('receiving_yards')
    te=x[x.position=='TE'].sort_values('receiving_yards')
    r=dict(qb=qb.player_name,qb_pass=qb.passing_yards,qb_rush=qb.rushing_yards,
           team_rush=x.rushing_yards.sum(),team_pass=x.passing_yards.sum())
    if len(rb): b=rb.iloc[-1]; r.update(rb=b.player_name,rb_rush=b.rushing_yards,rb_td=b.rushing_tds+b.receiving_tds)
    if len(wr): w=wr.iloc[-1]; r.update(wr=w.player_name,wr_rec=w.receiving_yards)
    if len(te): t=te.iloc[-1]; r.update(te=t.player_name,te_rec=t.receiving_yards,te_td=t.receiving_tds)
    return r
for gid in sys.argv[1:]:
    away,home,temp,wind=G[gid]; sides={}; ex={}
    for t in (away,home):
        now,best,hits,have,pool=tm.match(gid,t,temp,wind,top=1)
        pool=pool.assign(pct=pool.n_match/pool.n_have); sides[t]=(now,hits,have,pool)
    a=sides[away][3]; h=sides[home][3]
    m=a.reset_index().merge(h.reset_index(),on='game_id',suffixes=('_a','_h'))
    m=m[(m.offense_a==m.defense_h)&(m.defense_a==m.offense_h)&(m.n_have_a>=150)&(m.n_have_h>=150)]
    m['low']=m[['pct_a','pct_h']].min(1); m=m.sort_values('low',ascending=False).drop_duplicates('game_id').head(25)
    out=[]
    for _,r in m.iterrows():
        rec=dict(game_id=r.game_id,away_role=r.offense_a,home_role=r.offense_h,pts_a=r.off_points_a,pts_h=r.off_points_h,pct_a=r.pct_a,pct_h=r.pct_h,week=r.week_a)
        for side,t,idx in (('a',away,r['index_a']),('h',home,r['index_h'])):
            now,hits,have,pool=sides[t]
            lines=tm.explain(now,pool.loc[idx],hits,have)
            rec['miss_'+side]=[(n,v,pv,note) for n,v,pv,ok,note in lines if ok=='no']
            rec['n_'+side]=f"{int(pool.loc[idx].n_match)}/{int(pool.loc[idx].n_have)}"
        rec['roles_a']=roles(r.game_id,r.offense_a); rec['roles_h']=roles(r.game_id,r.offense_h)
        out.append(rec)
    pickle.dump(out,open(f'{S}/deep25_{gid}.pkl','wb')); print('done',gid,flush=True)
