# Rung-by-rung rates for chosen legs: S=<scratch> python3 src/lad.py legs.json
# legs.json rows: [game id (or AWAY_HOME for 2026 week 14), column such as a_rr / h_wr1y / h_qp / a_te1n, player display name, [rungs], defense team]
# Prints top-10 and top-25 matched-game counts, the player's own last 6 and what the defense allowed that role in its last 6.
import pandas as pd, numpy as np, sys, json
import os
S=os.environ['S']
PG=pd.read_parquet('data/processed/player_games.parquet',columns=['game_id','season','week','team','opponent_team','player_display_name','position','passing_yards','carries','rushing_yards','targets','receptions','receiving_yards','attempts'])
PG=PG[PG.season==2026].sort_values('week').fillna(0)
def allowed(deff,kind,n=6):
    x=PG[PG.opponent_team==deff]; out=[]
    for gid,g in list(x.groupby('game_id',sort=False))[-n:]:
        if kind=='pass': out.append(int(g.passing_yards.max()))
        elif kind=='rush':
            b=g[g.position=='RB'].sort_values('carries'); out.append(int(b.rushing_yards.iloc[-1]) if len(b) else 0)
        else:
            b=g[g.position==kind].sort_values(['targets','receiving_yards']); out.append(int(b.receiving_yards.iloc[-1]) if len(b) else 0)
    return out
PC={'qp':'passing_yards','rr':'rushing_yards','wr1y':'receiving_yards','wr2y':'receiving_yards','wr3y':'receiving_yards','te1y':'receiving_yards','wr1n':'receptions','wr2n':'receptions','te1n':'receptions'}
AL={'qp':'pass','rr':'rush','wr1y':'WR','te1y':'TE'}
for l in json.load(open(sys.argv[1])):
    g,col,nm,rungs,deff=l; c=col[2:]; pc=PC[c]; alw=AL.get(c)
    d=pd.read_pickle(f'{S}/rows25_{g if g[:2]=='20' else '2026_14_'+g}.pkl'); s=pd.to_numeric(d[col],errors='coerce').fillna(0)
    me=[int(v) for v in PG[PG.player_display_name==nm].tail(6)[pc]]; al=allowed(deff,alw) if alw else None
    print(f"{g} {nm} {pc[:4]} own{me} alw{al} top10{[int(v) for v in s.head(10)]} | "+' | '.join(f"{R}+ {int((s.head(10)>=R).sum())}/10 {int((s>=R).sum())}/25 own{sum(v>=R for v in me)}/{len(me)}"+(f" alw{sum(v>=R for v in al)}/6" if al else '') for R in rungs))
