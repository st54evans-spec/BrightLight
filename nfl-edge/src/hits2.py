import os,pandas as pd,sys
S=os.environ['S']; d=pd.read_pickle(f'{S}/rows25_2026_12_CAR_TB.pkl')
L={'TB -3 (win)':lambda r:r.ph-r.pa>3,'push at 3':lambda r:r.ph-r.pa==3,'CAR +3 (win)':lambda r:r.ph-r.pa<3,'CAR +3.5':lambda r:r.ph-r.pa<3.5,'TB ML':lambda r:r.ph>r.pa,'CAR ML':lambda r:r.pa>r.ph,
'margin<=3':lambda r:abs(r.ph-r.pa)<=3,'margin<=6':lambda r:abs(r.ph-r.pa)<=6,
'Over 43.5':lambda r:r.pa+r.ph>43.5,'Under 43.5':lambda r:r.pa+r.ph<43.5,'Over 40.5':lambda r:r.pa+r.ph>40.5,'Under 46.5':lambda r:r.pa+r.ph<46.5,
'CAR TT o20.5':lambda r:r.pa>20.5,'CAR TT o17.5':lambda r:r.pa>17.5,'TB TT o23.5':lambda r:r.ph>23.5,'TB TT o20.5':lambda r:r.ph>20.5,'TB TT o17.5':lambda r:r.ph>17.5,
'CAR RB1 rush o66.5':lambda r:r.a_rr>66.5,'TB RB1 rush o81.5':lambda r:r.h_rr>81.5,'TB RB1 rush o69.5':lambda r:r.h_rr>69.5,
'CAR QB o235.5':lambda r:r.a_qp>235.5,'CAR QB o199.5':lambda r:r.a_qp>199.5,'TB QB o203.5':lambda r:r.h_qp>203.5,'TB QB rush o15.5':lambda r:r.h_qr>15.5,
'CAR top rec o55.5':lambda r:r.a_wy>55.5,'CAR top rec o69.5':lambda r:r.a_wy>69.5,'CAR 2nd rec o44.5':lambda r:r.a_w2y>44.5,'TB top rec o38.5':lambda r:r.h_wy>38.5,'TB top rec o59.5':lambda r:r.h_wy>59.5,
'CAR RB1 rec o18.5':lambda r:r.a_rbrec>18.5,'TB RB1 rec o16.5':lambda r:r.h_rbrec>16.5,
'CAR RB1 TD':lambda r:r.a_rb in r.a_tds,'TB RB1 TD':lambda r:r.h_rb in r.h_tds,'CAR top rec TD':lambda r:r.a_wr in r.a_tds,'TB top rec TD':lambda r:r.h_wr in r.h_tds,
'first TD by TB side':lambda r:r.a_first in r.h_tds,'first TD = TB RB1':lambda r:r.a_first==r.h_rb,'first TD = CAR RB1':lambda r:r.a_first==r.a_rb,
'CAR RB1 16+ carries':lambda r:r.a_rc>=16,'TB RB1 16+ carries':lambda r:r.h_rc>=16}
for n in (10,25):
    x=d.head(n); print(f"\nTOP {n}: totals {list((x.pa+x.ph).astype(int))}\n margins TB-CAR {list((x.ph-x.pa).astype(int))}")
    print('  '+' · '.join(f"{k} {int(x.apply(f,axis=1).sum())}/{n}" for k,f in L.items()))
# CAR RB1 rush when 16+ carries
x=d[d.a_rc>=16]; print('CAR-role RB1 with 16+ carries:',list(zip(x.a_rb,x.a_rc,x.a_rr.astype(int))))
x=d[d.h_rc>=16]; print('TB-role RB1 with 16+ carries:',list(zip(x.h_rb,x.h_rc,x.h_rr.astype(int))))
