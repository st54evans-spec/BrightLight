import pandas as pd,os,sys
S=os.environ['S']; d=pd.read_pickle(f'{S}/rows25_2026_13_KC_LA.pkl')
d['tot']=d.pa+d.ph; d['m']=d.pa-d.ph  # KC minus LA
def lad(name,s,rungs,fmt='{}+'):
    out=[]
    for r in rungs:
        a=int((s.head(10)>=r).sum()); b=int((s>=r).sum()); out.append(f"{fmt.format(r)} {a}/10 {b}/25")
    print(f"{name:34s} top10 vals: {' '.join(str(int(v)) for v in s.head(10))}\n{'':34s} "+' | '.join(out))
lad('KC QB pass',d.a_qp,[150,175,200,225,250,275])
lad('KC QB pass TD',d.a_qtd,[1,2,3])
lad('KC QB rush',d.a_qr,[5,10,15,20,25])
lad('KC RB1 rush',d.a_rr,[25,40,50,60,70,80])
lad('KC RB1 carries',d.a_rc,[10,12,15,18])
lad('KC RB1 rec yds',d.a_rbrec,[5,10,15,20])
lad('KC top rec yds',d.a_wy,[25,40,50,60,70,80])
lad('KC top rec recs',d.a_wn,[2,3,4,5,6])
lad('KC 2nd rec yds',d.a_w2y,[25,30,40,50,60])
lad('KC 3rd rec yds',d.a_w3y,[15,20,25,30,40])
lad('KC team rush',d.a_rush,[60,75,90,100,120])
lad('KC points',d.pa,[10,14,17,20,21,24,27])
print()
lad('LA QB pass',d.h_qp,[150,175,200,225,250,275])
lad('LA QB pass TD',d.h_qtd,[1,2,3])
lad('LA RB1 rush',d.h_rr,[25,40,50,60,70,80])
lad('LA RB1 carries',d.h_rc,[10,12,15,18])
lad('LA RB2 rush',d.h_rb2r,[10,15,20,25,30,40])
lad('LA RB1+RB2 rush',d.h_rr+d.h_rb2r,[60,75,90,100,120])
lad('LA RB1 rec yds',d.h_rbrec,[5,10,15,20])
lad('LA top rec yds',d.h_wy,[25,40,50,60,70,80])
lad('LA top rec recs',d.h_wn,[2,3,4,5,6])
lad('LA 2nd rec yds',d.h_w2y,[25,30,40,50])
lad('LA team rush',d.h_rush,[60,75,90,100,120])
lad('LA points',d.ph,[10,14,17,20,21,24,27])
print()
lad('Total',d.tot,[30,34,37,40,41,44,45,48,51])
print('margins KC-LA top10:',list(d.m.head(10).astype(int)),' all:',list(d.m.astype(int)))
for sp in (-2.5,2.5,3.5,6.5,7.5,9.5,10.5,13.5):
    print(f" KC {sp:+} : {(d.m.head(10)+sp>0).sum()}/10 {(d.m+sp>0).sum()}/25    LA {sp:+} : {(-d.m.head(10)+sp>0).sum()}/10 {(-d.m+sp>0).sum()}/25")
td=lambda col,namecol: d.apply(lambda r: r[namecol] in r[col],axis=1)
for lab,s in [('KC RB1 TD',td('a_tds','a_rb')),('KC top rec TD',td('a_tds','a_wr')),('KC 2nd rec TD',td('a_tds','a_w2')),('KC QB rush TD',td('a_tds','a_qb')),('LA RB1 TD',td('h_tds','h_rb')),('LA RB2 TD',td('h_tds','h_rb2')),('LA top rec TD',td('h_tds','h_wr')),('LA 2nd rec TD',td('h_tds','h_w2')),
              ('first TD by KC side',d.a_firstteam==d.ar),('first TD KC RB1',d.a_first==d.a_rb),('first TD KC top rec',d.a_first==d.a_wr),('first TD LA RB1',d.a_first==d.h_rb),('first TD LA top rec',d.a_first==d.h_wr),
              ('both QBs 1+ pass TD',(d.a_qtd>=1)&(d.h_qtd>=1)),('KC wins',d.m>0)]:
    print(f"{lab:24s} {int(s.head(10).sum())}/10 {int(s.sum())}/25")
# conditional: LA RB1 rush when 15+ carries
x=d[d.h_rc>=15]; print('LA RB1 15+ carries:',len(x),'rush',list(x.h_rr.astype(int)))
x=d[d.a_rc>=15]; print('KC RB1 15+ carries:',len(x),'rush',list(x.a_rr.astype(int)))
