import pandas as pd, numpy as np
g=pd.read_csv('data/raw/games.csv'); g=g[(g.game_type=='REG')].copy()
rows=[]
for r in g.itertuples():
    for side in ('home','away'):
        h = side=='home'
        team = r.home_team if h else r.away_team; opp = r.away_team if h else r.home_team
        qb = r.home_qb_name if h else r.away_qb_name
        pf = r.home_score if h else r.away_score; pa = r.away_score if h else r.home_score
        sp = (-r.spread_line if h else r.spread_line) if pd.notna(r.spread_line) else np.nan   # team's own line: + = underdog
        rows.append(dict(season=r.season,week=r.week,game_id=r.game_id,team=team,opp=opp,home=h,qb=qb,pf=pf,pa=pa,line=sp))
t=pd.DataFrame(rows).sort_values(['season','team','week']).reset_index(drop=True)
out=[]
for (s,team),x in t.groupby(['season','team']):
    x=x.reset_index(drop=True)
    if x.qb.isna().all(): continue
    wk1=x.qb.iloc[0]
    for i in range(1,len(x)):
        cur=x.iloc[i]; prev=x.iloc[i-1]
        if pd.isna(cur.line) or pd.isna(prev.pf): continue
        starts_before=(x.qb.iloc[:i]==cur.qb).sum()
        top_before=x.qb.iloc[:i].value_counts()
        main=top_before.index[0]
        backup = cur.qb!=wk1 and cur.qb!=main and starts_before<=5 and (x.qb.iloc[:i]==main).sum()>=3
        out.append(dict(season=s,week=cur.week,game_id=cur.game_id,team=team,opp=cur.opp,home=cur.home,qb=cur.qb,main=main,starts_before=starts_before,backup=backup,
                        line=cur.line,pf=cur.pf,pa=cur.pa,prev_same_qb=prev.qb==cur.qb,prev_line=prev.line,prev_pf=prev.pf,prev_pa=prev.pa,prev_opp=prev.opp,prev_week=prev.week))
d=pd.DataFrame(out); d.to_pickle('data/processed/backup_dog.pkl')
print(len(d), int(d.backup.sum()))
ne=d[(d.season==2026)&(d.team=='NE')].tail(3); print(ne[['week','qb','main','starts_before','backup','line','prev_line','prev_pf','prev_pa','prev_opp']].to_string())
base=d[d.backup & d.prev_same_qb & (d.prev_pf>d.prev_pa) & (d.prev_line>0) & (d.line>0)]
def show(x,label):
    p=x[x.pf.notna()]
    w=(p.pf>p.pa).sum(); c=((p.pf+p.line)>p.pa).sum(); push=((p.pf+p.line)==p.pa).sum()
    print(f"\n{label}: {len(p)} games | won outright {w} | covered {c} | push {push}")
    for r in p.sort_values(['season','week']).itertuples():
        print(f"  {r.season} wk{r.week} {r.team} ({r.qb}, start {r.starts_before+1}, for {r.main}) {'vs' if r.home else 'at'} {r.opp} +{r.line:g}: {int(r.pf)}-{int(r.pa)} {'WON' if r.pf>r.pa else 'lost'}{'' if r.pf>r.pa else (', covered' if r.pf+r.line>r.pa else '')} | week before: beat {r.prev_opp} {int(r.prev_pf)}-{int(r.prev_pa)} as +{r.prev_line:g}")
show(base[(base.line>=1)&(base.line<=6.5)],'A. backup QB, won last week as an underdog, underdog again by 1 to 6.5')
show(base[(base.line>=3)&(base.line<=6.5)&base.home],'A2. same, at home, +3 to +6.5')
show(base[(base.line>=7)],'B. same but underdog by 7 or more')
b2=d[d.backup & d.prev_same_qb & (d.prev_pf>d.prev_pa) & (d.line>=1)&(d.line<=6.5)]
p=b2[b2.pf.notna()]; print('\nC. backup QB, won last week (any line), underdog by 1 to 6.5:',len(p),'won',int((p.pf>p.pa).sum()),'covered',int(((p.pf+p.line)>p.pa).sum()))
b3=d[d.backup & (d.line>=1)&(d.line<=6.5)]; p=b3[b3.pf.notna()]; print('D. any backup QB underdog by 1 to 6.5:',len(p),'won',int((p.pf>p.pa).sum()),'covered',int(((p.pf+p.line)>p.pa).sum()))
b4=d[(d.line>=1)&(d.line<=6.5)]; p=b4[b4.pf.notna()]; print('E. all underdogs by 1 to 6.5 since 1999:',len(p),'won',int((p.pf>p.pa).sum()),'covered',int(((p.pf+p.line)>p.pa).sum()))
b5=d[d.backup & d.prev_same_qb & (d.prev_pf>d.prev_pa) & (d.prev_line>0) & (d.line<0)]; p=b5[b5.pf.notna()]; print('F. backup QB, won last week as dog, favored next:',len(p),'won',int((p.pf>p.pa).sum()))
# two straight wins with the backup
