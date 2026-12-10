import os,sys,json,re,glob
import numpy as np, pandas as pd
sys.path.insert(0,'src'); import twins
S=os.environ['S']; PROPS=json.load(open(os.environ.get('PROPS',f'{S}/props13.json')))
norm=lambda s: re.sub(r"[^a-z ]","",re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?","",str(s).lower())).strip()
PN={norm(k):v for k,v in PROPS.items()}
PG=pd.read_parquet('data/processed/player_games.parquet',columns=['game_id','season','week','team','opponent_team','player_display_name','position','passing_yards','carries','rushing_yards','targets','receptions','receiving_yards','attempts','offense_pct'])
PG=PG[PG.season==2026].sort_values('week').fillna(0); PG['n']=PG.player_display_name.map(norm)
G=pd.read_csv('data/raw/games.csv'); C=twins.load()
RUNG={'pass':[150,175,200,225,250,275,300],'rush':[25,40,50,60,70,80,100],'rec':[15,25,40,50,60,70,80,100],'recs':[2,3,4,5,6,7]}
def allowed(deff,kind,n=6):
    x=PG[PG.opponent_team==deff]; out=[]
    for gid,g in list(x.groupby('game_id',sort=False))[-n:]:
        if kind=='pass': out.append(int(g.passing_yards.max()))
        elif kind=='rush':
            b=g[g.position=='RB'].sort_values('carries'); out.append(int(b.rushing_yards.iloc[-1]) if len(b) else 0)
        else:
            b=g[g.position==kind].sort_values(['targets','receiving_yards']); out.append(int(b.receiving_yards.iloc[-1]) if len(b) else 0)
    return out
SPEC={'QB':[('passing_yds','qp','pass','passing_yards','pass')],'RB1':[('rushing_yds','rr','rush','rushing_yards','rush')],
 'WR1':[('receiving_yds','wr1y','rec','receiving_yards','WR'),('receptions','wr1n','recs','receptions',None)],
 'WR2':[('receiving_yds','wr2y','rec','receiving_yards',None),('receptions','wr2n','recs','receptions',None)],
 'WR3':[('receiving_yds','wr3y','rec','receiving_yards',None)],
 'TE1':[('receiving_yds','te1y','rec','receiving_yards','TE'),('receptions','te1n','recs','receptions',None)]}
rows=[]
for gid in sys.argv[1:]:
    g=G[G.game_id==gid].iloc[0]; A,H=g.away_team,g.home_team
    d=pd.read_pickle(f'{S}/rows25_{gid}.pkl'); cell=twins.upcoming_cell(C,gid)
    for t,p,deff in ((A,'a_',H),(H,'h_',A)):
        c=cell[cell.offense==t].iloc[0]
        tg=PG[PG.team==t]; last3=sorted(tg.week.unique())[-3:]
        # Top player out (person, 2026-12-08): his line does not move to the next man, and the passing game takes a hit.
        # See topout.py. The next man gets no floor leg; the quarterback's passing floor drops one rung when the top WR or TE is out.
        to=twins.top_out_roles(t,g.season,g.week)
        for role,specs in SPEC.items():
            nm=(g.away_qb_name if t==A else g.home_qb_name) if role=='QB' else c.get(f'off_{role}_player_display_name')
            if not isinstance(nm,str): continue
            me=PG[(PG.n==norm(nm))&(PG.team==t)].tail(6); pr=PN.get(norm(nm),{})
            led=sum(int(len(tg[tg.week==w]) and tg[tg.week==w].sort_values('targets').n.iloc[-1]==norm(nm)) for w in last3)
            for ptype,col,kind,pgcol,alw in specs:
                s=pd.to_numeric(d[p+col],errors='coerce').fillna(0); vals=[int(v) for v in me[pgcol]]
                al=allowed(deff,alw) if alw else None
                line=pr.get(ptype); best=None
                for R in RUNG[kind]:
                    m10=int((s.head(10)>=R).sum()); m25=int((s>=R).sum()); ow=sum(v>=R for v in vals); a=sum(v>=R for v in al) if al else None
                    if m10>=9 and m25>=21 and len(vals)>=4 and ow>=len(vals)-1 and (a is None or a>=5): best=(R,m10,m25,ow,a)
                note=''
                if best and role[:2] in to and role in ('RB1','TE1','WR2'): best=None; note=f'next man for {to[role[:2]][0]}: no floor'
                elif best and role=='QB' and (set(to)&{'WR','TE'}):
                    k=RUNG[kind].index(best[0]); who=', '.join(to[x][0] for x in ('WR','TE') if x in to)
                    if k==0: best=None; note=f'{who} out: no passing floor'
                    else:
                        R=RUNG[kind][k-1]; best=(R,int((s.head(10)>=R).sum()),int((s>=R).sum()),sum(v>=R for v in vals),sum(v>=R for v in al) if al else None); note=f'{who} out: floor one rung lower'
                rec=dict(gid=gid[8:],team=t,role=role,name=nm,prop=ptype,line=line[0] if line else None,src=line[3] if line else '',
                         floor=best[0] if best else None,f_m10=best[1] if best else None,f_m25=best[2] if best else None,f_own=f"{best[3]}/{len(vals)}" if best else '',f_alw=best[4] if best else None,
                         own=vals,alw=al,led3=led,topout=note,carr=[int(v) for v in me.carries] if role=='RB1' else None,tgts=[int(v) for v in me.targets] if role!='QB' and role!='RB1' else None)
                if line:
                    L=line[0]; rec.update(o10=int((s.head(10)>L).sum()),o25=int((s>L).sum()),o_own=f"{sum(v>L for v in vals)}/{len(vals)}",o_alw=(sum(v>L for v in al) if al else None),odds=line[1])
                rows.append(rec)
df=pd.DataFrame(rows); df.to_pickle(f'{S}/cands13.pkl')
pd.set_option('display.width',320); pd.set_option('display.max_rows',500); pd.set_option('display.max_colwidth',40)
f=df[df.floor.notna()]
print('FLOORS (matches 9+/10 and 21+/25, own all but one of last games, defense allowed it 5+ of 6):')
print(f[['gid','team','role','name','prop','line','floor','f_m10','f_m25','f_own','f_alw','own','alw','led3','carr','topout']].to_string(index=False))
t=df[df.topout!='']
if len(t): print('\nTOP PLAYER OUT (floor removed or lowered):'); print(t[['gid','team','role','name','prop','floor','own','topout']].to_string(index=False))
if 'o10' not in df: df['o10']=np.nan; df['o25']=np.nan; df['o_own']=''; df['o_alw']=np.nan; df['odds']=np.nan
n=df[df.line.notna()&(df.o10>=7)&(df.o25>=15)]
print('\nNEAR THE LINE (true line over in 7+/10 and 15+/25):')
print(n[['gid','team','role','name','prop','line','odds','o10','o25','o_own','o_alw','own','alw','led3','carr']].to_string(index=False))
