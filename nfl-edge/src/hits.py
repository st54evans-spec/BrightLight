import sys,os,pandas as pd
S=os.environ['S']
L={
'2026_12_NO_CIN':dict(sp=9.5,tot=48.5,legs={'CIN -9.5':lambda r:r.ph-r.pa>9.5,'NO +9.5':lambda r:r.pa-r.ph>-9.5,'Under 48.5':lambda r:r.pa+r.ph<48.5,'NO TT u19.5':lambda r:r.pa<19.5,'CIN TT o27.5':lambda r:r.ph>27.5,'NO QB rush o22.5':lambda r:r.a_qr>22.5,'CIN top rec o92.5':lambda r:r.h_wy>92.5,'CIN RB1 o44.5':lambda r:r.h_rr>44.5,'CIN QB pass o280.5':lambda r:r.h_qp>280.5}),
'2026_12_BAL_HOU':dict(legs={'HOU -6.5':lambda r:r.ph-r.pa>6.5,'BAL +6.5':lambda r:r.pa-r.ph>-6.5,'Over 47.5':lambda r:r.pa+r.ph>47.5,'BAL RB1 o53.5':lambda r:r.a_rr>53.5,'HOU top rec o60.5':lambda r:r.h_wy>60.5,'BAL top rec o74.5':lambda r:r.a_wy>74.5,'HOU QB o262.5':lambda r:r.h_qp>262.5,'HOU TT o26.5':lambda r:r.ph>26.5}),
'2026_12_NYG_IND':dict(legs={'NYG -5.5':lambda r:r.pa-r.ph>5.5,'IND +5.5':lambda r:r.ph-r.pa>-5.5,'Over 41.5':lambda r:r.pa+r.ph>41.5,'NYG TT o22.5':lambda r:r.pa>22.5,'NYG RB1 o75.5':lambda r:r.a_rr>75.5,'IND QB rush o38.5':lambda r:r.h_qr>38.5,'NYG top rec o65.5':lambda r:r.a_wy>65.5,'IND RB1 o73.5':lambda r:r.h_rr>73.5}),
'2026_12_TEN_JAX':dict(legs={'JAX -14':lambda r:r.ph-r.pa>14,'JAX -10.5':lambda r:r.ph-r.pa>10.5,'TEN +14':lambda r:r.pa-r.ph>-14,'Over 48.5':lambda r:r.pa+r.ph>48.5,'JAX TT o30.5':lambda r:r.ph>30.5,'TEN TT u17.5':lambda r:r.pa<17.5,'JAX QB o253.5':lambda r:r.h_qp>253.5,'JAX RB1 o76.5':lambda r:r.h_rr>76.5,'TEN RB1 o54.5':lambda r:r.a_rr>54.5,'JAX top rec o68.5':lambda r:r.h_wy>68.5}),
'2026_12_NYJ_MIA':dict(legs={'NYJ -5.5':lambda r:r.pa-r.ph>5.5,'MIA +5.5':lambda r:r.ph-r.pa>-5.5,'Over 39.5':lambda r:r.pa+r.ph>39.5,'NYJ TT o22.5':lambda r:r.pa>22.5,'MIA TT o17.5':lambda r:r.ph>17.5,'NYJ RB1 o62.5':lambda r:r.a_rr>62.5,'MIA RB1 o68.5':lambda r:r.h_rr>68.5,'NYJ top rec o57.5':lambda r:r.a_wy>57.5,'NYJ QB o202.5':lambda r:r.a_qp>202.5}),
'2026_12_ATL_MIN':dict(legs={'MIN -7':lambda r:r.ph-r.pa>7,'ATL +7':lambda r:r.pa-r.ph>-7,'Over 41.5':lambda r:r.pa+r.ph>41.5,'ATL RB1 o75.5':lambda r:r.a_rr>75.5,'MIN top rec o85.5':lambda r:r.h_wy>85.5,'MIN QB o248.5':lambda r:r.h_qp>248.5,'ATL QB o201.5':lambda r:r.a_qp>201.5,'MIN RB1 o58.5':lambda r:r.h_rr>58.5}),
'2026_12_NE_LAC':dict(legs={'NE -3':lambda r:r.pa-r.ph>3,'LAC +3':lambda r:r.ph-r.pa>-3,'Over 34.5':lambda r:r.pa+r.ph>34.5,'NE RB1 o48.5':lambda r:r.a_rr>48.5,'LAC RB1 o63.5':lambda r:r.h_rr>63.5,'NE TT o17.5':lambda r:r.pa>17.5}),
'2026_12_WAS_ARI':dict(legs={'WAS -6.5':lambda r:r.pa-r.ph>6.5,'ARI +6.5':lambda r:r.ph-r.pa>-6.5,'Over 41.5':lambda r:r.pa+r.ph>41.5,'WAS TT o24.5':lambda r:r.pa>24.5,'WAS QB rush o31.5':lambda r:r.a_qr>31.5,'WAS QB o227.5':lambda r:r.a_qp>227.5,'WAS RB1 o52.5':lambda r:r.a_rr>52.5,'ARI top rec o60.5':lambda r:r.h_wy>60.5,'ARI TT u17.5':lambda r:r.ph<17.5}),
'2026_12_SEA_SF':dict(legs={'SEA -1.5':lambda r:r.pa-r.ph>1.5,'SF +1.5':lambda r:r.ph-r.pa>-1.5,'Under 42.5':lambda r:r.pa+r.ph<42.5,'SEA RB1 o55.5':lambda r:r.a_rr>55.5,'SF TT u20.5':lambda r:r.ph<20.5,'SEA top rec o97.5':lambda r:r.a_wy>97.5,'SF RB1 o54.5':lambda r:r.h_rr>54.5}),
'2026_12_LV_CLE':dict(legs={'LV +4.5':lambda r:r.pa-r.ph>-4.5,'CLE -4.5':lambda r:r.ph-r.pa>4.5,'Under 39.5':lambda r:r.pa+r.ph<39.5,'LV RB1 o42.5':lambda r:r.a_rr>42.5,'CLE RB1 o60.5':lambda r:r.h_rr>60.5,'CLE QB o208.5':lambda r:r.h_qp>208.5}),
}
for gid in sys.argv[1:]:
    d=pd.read_pickle(f'{S}/rows_{gid}.pkl')
    print(f"{gid}: totals {list((d.pa+d.ph).astype(int))} | margins(home-away) {list((d.ph-d.pa).astype(int))}")
    print('   '+' · '.join(f"{k} {int(d.apply(f,axis=1).sum())}/{len(d)}" for k,f in L[gid]['legs'].items()))
    # RB TD rate and first TD
    print(f"   away RB1 scored: {sum(r.a_rb in r.a_tds for _,r in d.iterrows())}/10, home RB1 scored: {sum(r.h_rb in r.h_tds for _,r in d.iterrows())}/10, away top rec scored {sum(r.a_wr in r.a_tds for _,r in d.iterrows())}/10, home top rec scored {sum(r.h_wr in r.h_tds for _,r in d.iterrows())}/10")
