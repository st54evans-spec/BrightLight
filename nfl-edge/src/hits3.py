# Alt-line ladders from the matched games of one upcoming game: python3 src/hits3.py <game_id>
# Receivers are split by position: WR1-3 against past wide receivers, TE1 against past tight ends.
# A tight end (or any named player) is never graded on a "top receiver" rate.
import pandas as pd,os,sys
S=os.environ['S']; gid=sys.argv[1] if len(sys.argv)>1 else '2026_13_KC_LA'
A,H=gid.split('_')[2:4]; d=pd.read_pickle(f'{S}/rows25_{gid}.pkl')
d['tot']=d.pa+d.ph; d['m']=d.pa-d.ph  # away minus home
def lad(name,s,rungs,fmt='{}+'):
    out=[]
    for r in rungs:
        a=int((s.head(10)>=r).sum()); b=int((s>=r).sum()); out.append(f"{fmt.format(r)} {a}/10 {b}/25")
    print(f"{name:34s} top10 vals: {' '.join(str(int(v)) for v in s.head(10))}\n{'':34s} "+' | '.join(out))
for T,p,pts in ((A,'a_',d.pa),(H,'h_',d.ph)):
    g=lambda c: d[p+c]
    lad(f'{T} QB pass',g('qp'),[150,175,200,225,250,275])
    lad(f'{T} QB pass TD',g('qtd'),[1,2,3])
    lad(f'{T} QB rush',g('qr'),[5,10,15,20,25])
    lad(f'{T} RB1 rush',g('rr'),[25,40,50,60,70,80])
    lad(f'{T} RB1 carries',g('rc'),[10,12,15,18])
    lad(f'{T} RB2 rush',g('rb2r'),[10,15,20,25,30,40])
    lad(f'{T} RB1+RB2 rush',g('rr')+g('rb2r'),[60,75,90,100,120])
    lad(f'{T} RB1 rec yds',g('rbrec'),[5,10,15,20])
    lad(f'{T} WR1 rec yds',g('wr1y'),[25,40,50,60,70,80])
    lad(f'{T} WR1 receptions',g('wr1n'),[2,3,4,5,6])
    lad(f'{T} WR2 rec yds',g('wr2y'),[15,25,30,40,50,60])
    lad(f'{T} WR2 receptions',g('wr2n'),[2,3,4,5])
    lad(f'{T} WR3 rec yds',g('wr3y'),[10,15,20,25,30,40])
    lad(f'{T} TE1 rec yds (tight end)',g('te1y'),[10,15,20,25,30,40,50,60])
    lad(f'{T} TE1 receptions (tight end)',g('te1n'),[1,2,3,4,5])
    lad(f'{T} TE1 targets (tight end)',g('te1t'),[2,3,4,5,6,8])
    te_led=(g('te1y')>=g('wr1y'))&(g('te1y')>=g('wr2y'))&(g('te1y')>0)
    print(f"{T+' TE1 led the team in rec yds':34s} {int(te_led.head(10).sum())}/10 {int(te_led.sum())}/25")
    lad(f'{T} team rush',g('rush'),[60,75,90,100,120])
    lad(f'{T} points',pts,[10,14,17,20,21,24,27])
    print()
lad('Total',d.tot,[30,34,37,40,41,44,45,48,51])
print(f'margins {A}-{H} top10:',list(d.m.head(10).astype(int)),' all:',list(d.m.astype(int)))
for sp in (-2.5,2.5,3.5,6.5,7.5,9.5,10.5,13.5):
    print(f" {A} {sp:+} : {(d.m.head(10)+sp>0).sum()}/10 {(d.m+sp>0).sum()}/25    {H} {sp:+} : {(-d.m.head(10)+sp>0).sum()}/10 {(-d.m+sp>0).sum()}/25")
td=lambda col,namecol: d.apply(lambda r: r[namecol] in r[col],axis=1)
rows=[]
for T,p in ((A,'a_'),(H,'h_')):
    rows+=[(f'{T} RB1 TD',td(p+'tds',p+'rb')),(f'{T} RB2 TD',td(p+'tds',p+'rb2')),(f'{T} WR1 TD',d[p+'wr1td']>0),(f'{T} WR2 TD',d[p+'wr2td']>0),
           (f'{T} TE1 TD (tight end)',d[p+'te1td']>0),(f'{T} QB rush TD',td(p+'tds',p+'qb')),
           (f'first TD {T} RB1',d.a_first==d[p+'rb']),(f'first TD {T} WR1',d.a_first==d[p+'wr1ab']),(f'first TD {T} TE1',d.a_first==d[p+'te1ab'])]
rows+=[(f'first TD by {A} side',d.a_firstteam==d.ar),('both QBs 1+ pass TD',(d.a_qtd>=1)&(d.h_qtd>=1)),(f'{A} wins',d.m>0)]
for lab,s in rows: print(f"{lab:26s} {int(s.head(10).sum())}/10 {int(s.sum())}/25")
for T,p in ((H,'h_'),(A,'a_')):
    x=d[d[p+'rc']>=15]; print(f'{T} RB1 15+ carries:',len(x),'rush',list(x[p+'rr'].astype(int)))
