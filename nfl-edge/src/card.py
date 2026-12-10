# One-page read of an upcoming game for building a card: python3 src/card.py <game_id> [<game_id> ...]
# Needs $S/rows25_<gid>.pkl (from show3.py) and $S/props13.json style FanDuel lines ($PROPS).
# For every slotted player with a line: hit rate of the true line and the alt rungs in the top 10 / top 25
# matched games (his own position's ladder), his own last 6 games, and what this defense allowed that role.
import os, sys, json, re
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import twins, topout
S = os.environ["S"]; PROPS = json.load(open(os.environ.get("PROPS", f"{S}/props13.json")))
norm = lambda s: re.sub(r"[^a-z ]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", str(s).lower())).strip()
PN = {norm(k): v for k, v in PROPS.items()}
PG = pd.read_parquet("data/processed/player_games.parquet", columns=["game_id", "season", "week", "team", "opponent_team",
     "player_display_name", "position", "passing_yds" if False else "passing_yards", "passing_tds", "carries", "rushing_yards",
     "rushing_tds", "targets", "receptions", "receiving_yards", "receiving_tds", "attempts"])
PG = PG[PG.season == 2026].sort_values("week")
for _c in ("passing_yards", "carries", "rushing_yards", "targets", "receptions", "receiving_yards", "rushing_tds", "receiving_tds"):
    PG[_c] = PG[_c].fillna(0)
BRIEF = os.environ.get("BRIEF") == "1"


def floors(s, kind):
    """Highest rung that hit 9+ of the top 10 and 21+ of 25, and highest that hit 7+ of 10 and 17+ of 25."""
    s = pd.to_numeric(s, errors="coerce").fillna(0); n = len(s); a = b = None
    for r in RUNG[kind]:
        t10, t25 = int((s.head(10) >= r).sum()), int((s >= r).sum())
        if t10 >= 9 and t25 >= 0.84 * n: a = f"{r}+ ({t10}/10 {t25}/{n})"
        if t10 >= 7 and t25 >= 0.68 * n: b = f"{r}+ ({t10}/10 {t25}/{n})"
    return f"floor {a or 'none'} | 7-of-10 rung {b or 'none'}"
G = pd.read_csv("data/raw/games.csv"); C = twins.load()
RUNG = {"pass": [150, 175, 200, 225, 250, 275, 300], "rush": [25, 40, 50, 60, 70, 80, 100], "rec": [15, 25, 40, 50, 60, 70, 80, 100],
        "recs": [2, 3, 4, 5, 6, 7]}


def rate(s, line):
    s = pd.to_numeric(s, errors="coerce").fillna(0)
    return f"{int((s.head(10) > line).sum())}/10 {int((s > line).sum())}/{len(s)}"


def ladder(s, kind):
    s = pd.to_numeric(s, errors="coerce").fillna(0)
    return " | ".join(f"{r}+ {int((s.head(10) >= r).sum())}/10 {int((s >= r).sum())}/{len(s)}" for r in RUNG[kind])


def own(name, col, n=6):
    x = PG[PG.player_display_name.map(norm) == norm(name)].tail(n)
    return [int(v) for v in x[col].fillna(0)], [int(v) for v in x.week]


def allowed(deff, kind, n=6):
    """What this defense gave up to the role in its last n games: QB pass, lead back rush, top WR, top TE."""
    x = PG[PG.opponent_team == deff]; out = []
    for gid, g in list(x.groupby("game_id", sort=False))[-n:]:
        if kind == "pass": out.append(int(g.passing_yards.fillna(0).max()))
        elif kind == "rush":
            b = g[g.position == "RB"].sort_values("carries"); out.append(int(b.rushing_yards.iloc[-1]) if len(b) else 0)
        else:
            b = g[g.position == kind].sort_values(["targets", "receiving_yards"]); out.append(int(b.receiving_yards.fillna(0).iloc[-1]) if len(b) else 0)
    return out


def player_block(d, p, team, deff, role, name, lines_out):
    pr = PN.get(norm(name))
    spec = {"QB": [("passing_yds", "qp", "pass", "passing_yards", "pass"), ("rushing_yds", "qr", None, "rushing_yards", None)],
            "RB1": [("rushing_yds", "rr", "rush", "rushing_yards", "rush"), ("receiving_yds", "rbrec", None, "receiving_yards", None)],
            "WR1": [("receiving_yds", "wr1y", "rec", "receiving_yards", "WR"), ("receptions", "wr1n", "recs", "receptions", None)],
            "WR2": [("receiving_yds", "wr2y", "rec", "receiving_yards", None), ("receptions", "wr2n", "recs", "receptions", None)],
            "WR3": [("receiving_yds", "wr3y", "rec", "receiving_yards", None)],
            "TE1": [("receiving_yds", "te1y", "rec", "receiving_yards", "TE"), ("receptions", "te1n", "recs", "receptions", None)]}[role]
    print(f"  {team} {role} {name}" + ("" if pr else "  (no FanDuel line found)"))
    for ptype, col, lad, pgcol, alw in spec:
        s = d[p + col]; line = pr.get(ptype) if pr else None
        vals, wks = own(name, pgcol)
        txt = f"     {ptype.replace('_yds',' yds')}: "
        if line:
            L = line[0]; ov = sum(v > L for v in vals)
            txt += f"FanDuel {L} ({line[1]}/{line[2]}{'' if line[3]=='FD' else ' avg of books'}) | matches over {rate(s, L)} | own last {len(vals)}: {vals} over {ov}/{len(vals)}"
            lines_out.append(dict(team=team, role=role, name=name, prop=ptype, line=L, o=line[1], m10=int((pd.to_numeric(s,errors='coerce').fillna(0).head(10) > L).sum()),
                                  m25=int((pd.to_numeric(s,errors='coerce').fillna(0) > L).sum()), own=ov, ownn=len(vals), vals=vals))
        else:
            txt += f"no line | own last {len(vals)}: {vals}"
        if alw: txt += f" | {deff} allowed that role last 6: {allowed(deff, alw)}"
        if lad and BRIEF: txt += " | " + floors(s, lad)
        print(txt)
        if lad and not BRIEF: print(f"        matched games top 10: {[int(v) for v in pd.to_numeric(s,errors='coerce').fillna(0).head(10)]}\n        ladder: {ladder(s, lad)}")
    if pr and pr.get("anytime_td"):
        if role == "RB1": td = d.apply(lambda r: r[p + "rb"] in r[p + "tds"], axis=1)
        elif role in ("WR1", "WR2", "TE1"): td = d[p + role.lower() + "td"] > 0
        else: td = None
        if td is not None:
            x = PG[PG.player_display_name.map(norm) == norm(name)].tail(6)
            print(f"     anytime TD: FanDuel {pr['anytime_td'][1]} | matches {int(td.head(10).sum())}/10 {int(td.sum())}/{len(td)} | own last 6 TDs: {[int(a+b) for a,b in zip(x.rushing_tds.fillna(0), x.receiving_tds.fillna(0))]}")


def game(gid):
    g = G[G.game_id == gid].iloc[0]; A, H = g.away_team, g.home_team
    d = pd.read_pickle(f"{S}/rows25_{gid}.pkl"); d["tot"] = d.pa + d.ph; d["m"] = d.pa - d.ph
    sp = g.spread_line  # positive: home favored
    fav, dog, fl = (H, A, sp) if sp > 0 else (A, H, -sp)
    fm = -d.m if sp > 0 else d.m   # favorite margin
    print(f"\n{'='*100}\n{A} at {H} | {g.weekday} {g.gametime} ET | {fav} -{fl}, total {g.total_line} | roof {g.roof}")
    print(f"matched scores ({A}-{H} roles), top 10: {[f'{int(a)}-{int(b)}' for a,b in zip(d.pa.head(10), d.ph.head(10))]}")
    print(f"   lower-side match pct top 10: {[round(min(a,b)*100) for a,b in zip(d.get('pct_a', pd.Series([np.nan]*len(d))).head(10), d.get('pct_h', pd.Series([np.nan]*len(d))).head(10))] if 'pct_a' in d else 'n/a'}")
    print(f"   {fav} wins {int((fm.head(10)>0).sum())}/10 {int((fm>0).sum())}/{len(d)} | {fav} -{fl} covers {int((fm.head(10)>fl).sum())}/10 {int((fm>fl).sum())}/{len(d)}"
          f" | {dog} +{fl} {int((fm.head(10)<fl).sum())}/10 {int((fm<fl).sum())}/{len(d)} | {dog} +{fl+7} {int((fm.head(10)<fl+7).sum())}/10 {int((fm<fl+7).sum())}/{len(d)}"
          f" | {dog} +{fl+10} {int((fm.head(10)<fl+10).sum())}/10 {int((fm<fl+10).sum())}/{len(d)}")
    T = g.total_line
    print(f"   total over {T}: {rate(d.tot, T)} | over {T-7}: {rate(d.tot, T-7)} | over {T-10}: {rate(d.tot, T-10)} | under {T+7}: {int((d.tot.head(10)<T+7).sum())}/10 {int((d.tot<T+7).sum())}/{len(d)} | totals top 10 {[int(v) for v in d.tot.head(10)]}")
    for t, pts in ((A, d.pa), (H, d.ph)):
        print(f"   {t} points top 10 {[int(v) for v in pts.head(10)]} | 14+ {rate(pts,13.5)} | 17+ {rate(pts,16.5)} | 20+ {rate(pts,19.5)} | 24+ {rate(pts,23.5)}")
    cell = twins.upcoming_cell(C, gid); out = []
    for t, p, deff in ((A, "a_", H), (H, "h_", A)):
        c = cell[cell.offense == t].iloc[0]
        topout_now = twins.top_out_roles(t, g.season, g.week)
        for pos, (nm, u, y) in topout_now.items():
            print("\n".join(topout.banner(t, pos, nm, u, y, int(g.season))))
        for role, col in (("QB", "off_QB1"), ("RB1", "off_RB1"), ("WR1", "off_WR1"), ("WR2", "off_WR2"), ("WR3", "off_WR3"), ("TE1", "off_TE1")):
            nm = c.get(col + "_player_display_name")
            if role == "QB": nm = g.away_qb_name if t == A else g.home_qb_name
            if isinstance(nm, str):
                if role == "QB" and set(topout_now) & {"WR", "TE"}:
                    print(f"  ({t} passing floor: use one rung lower than shown, top {' and '.join(x for x in ('WR', 'TE') if x in topout_now)} out)")
                if role[:2] in topout_now and role in ("RB1", "TE1", "WR2"):
                    print(f"  ({nm} is the next man for {topout_now[role[:2]][0]}: no floor leg off this line)")
                player_block(d, p, t, deff, role, nm, out)
        x = d[d[p + "rc"] >= 15]
        print(f"     {t} lead back with 15+ carries in the matches: {len(x)} games, rushing {[int(v) for v in x[p+'rr']]}")
    pd.DataFrame(out).assign(gid=gid).to_pickle(f"{S}/legs_{gid}.pkl")


for gid in sys.argv[1:]:
    game(gid)
