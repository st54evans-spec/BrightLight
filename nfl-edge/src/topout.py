# Top-player-out study: when an offense's top wide receiver, tight end or running back does not play,
# what the next man at his spot, the other spots and the whole unit did, against the same team's
# games with him. Game by game: every row is one team-game, compared with that team's own last 4
# games in which the top player played. Nothing is pooled across teams before counting.
#
#   python3 src/topout.py build            -> data/processed/top_out_games.parquet
#   python3 src/topout.py summary          -> counts, out games against games with him (same quarterback)
#   python3 src/topout.py recent [N]       -> the last N out games, one line each
#   python3 src/topout.py team DAL 2026    -> that team's out games this season
#   python3 src/topout.py check "Name,Name" -> which of these players are their team's top guy right now
#   NFL_OUT="Name,Name" python3 src/topout.py game 2026_14_XXX_YYY -> for an upcoming game: the banner card.py
#              prints, plus the most similar past offenses that were also missing their top guy at that spot
#
# Definitions (each player against his own last 4 games for that team, that season):
#   top guy  = the WR / TE / RB with the most targets (carries for a back) a game over his last 4, and at least
#              WR 7.5 targets and 60 yards, TE 5.5 targets and 40 yards, RB 14 carries and 55 rushing yards
#   out      = the team played and he has no stat line, within 4 team games of his last appearance
#   usual    = the team's (or a player's own) average over the last 4 games in which the top guy played
#   next man = the highest-usage player at the same position who did play
import os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROC = os.path.join(ROOT, "data", "processed"); RAW = os.path.join(ROOT, "data", "raw")
OUTF = os.path.join(PROC, "top_out_games.parquet")
FIRST_SEASON = 2012
TOP = {"WR": ("targets", "receiving_yards", 7.5, 60.0), "TE": ("targets", "receiving_yards", 5.5, 40.0),
       "RB": ("carries", "rushing_yards", 14.0, 55.0)}
N = 4; MAX_MISSED = 4


def load():
    cols = ["player_id", "player_display_name", "position", "season", "week", "season_type", "game_id", "team",
            "targets", "receptions", "receiving_yards", "carries", "rushing_yards", "attempts", "passing_yards"]
    p = pd.read_parquet(os.path.join(PROC, "player_games.parquet"), columns=cols)
    p = p[(p.season >= FIRST_SEASON) & (p.season_type == "REG")].copy()
    for c in cols[8:]:
        p[c] = p[c].fillna(0)
    p = p[(p.targets + p.carries + p.attempts + p.receptions) > 0]
    g = pd.read_csv(os.path.join(RAW, "games.csv"))
    g = g[(g.season >= FIRST_SEASON) & (g.game_type == "REG") & g.home_score.notna()]
    return p, g


def top_now(team, season, p=None, g=None, before_week=None):
    """The team's top guy at each spot going into its next game (or into before_week), for the card scripts."""
    if p is None:
        p, g = load()
    tg = g[(g.season == season) & ((g.home_team == team) | (g.away_team == team))].sort_values("week")
    if before_week is not None and not pd.isna(before_week):
        tg = tg[tg.week < before_week]
    games = list(tg.game_id); q = p[(p.season == season) & (p.team == team)]
    idx = {gid: i for i, gid in enumerate(games)}
    q = q[q.game_id.isin(idx)].assign(k=lambda d: d.game_id.map(idx))
    out = {}
    for pos, (use, yds, mu, my) in TOP.items():
        best = None
        for pid, d in q[q.position == pos].groupby("player_id"):
            d = d.sort_values("k")
            if d.k.max() < len(games) - 1 - MAX_MISSED or len(d) < 3:
                continue
            l4 = d.tail(N); u = l4[use].mean(); y = l4[yds].mean()
            if best is None or u > best[1]:
                best = (d.player_display_name.iloc[-1], u, y)
        if best and best[1] >= mu and best[2] >= my:
            out[pos] = best
    return out


def build(only=None):
    """only = a season: rebuild that season's rows and keep the rest of the saved table (about 20 seconds, for refresh.sh)."""
    p, g = load()
    pts = {}
    for r in g.itertuples():
        pts[(r.game_id, r.home_team)] = r.home_score; pts[(r.game_id, r.away_team)] = r.away_score
    rows = []
    sched = pd.concat([g[["season", "week", "game_id", "home_team"]].rename(columns={"home_team": "team"}),
                       g[["season", "week", "game_id", "away_team"]].rename(columns={"away_team": "team"})])
    for (season, team), tg in sched.groupby(["season", "team"]):
        if only and season != only:
            continue
        games = list(tg.sort_values("week").game_id); idx = {x: i for i, x in enumerate(games)}
        q = p[(p.season == season) & (p.team == team) & p.game_id.isin(idx)].copy()
        if q.empty:
            continue
        q["k"] = q.game_id.map(idx)
        tm = q.groupby("k").agg(pass_yds=("passing_yards", "sum"), rush_yds=("rushing_yards", "sum"))
        tm["tot"] = tm.pass_yds + tm.rush_yds
        tm["pts"] = [pts[(games[k], team)] for k in tm.index]
        qb = q[q.attempts > 0].sort_values("attempts").groupby("k").tail(1).set_index("k").player_id
        byp = {pid: d.sort_values("k") for pid, d in q[q.position.isin(TOP)].groupby("player_id")}
        pos_of = {pid: d.position.iloc[0] for pid, d in byp.items()}
        name = {pid: d.player_display_name.iloc[0] for pid, d in byp.items()}

        def usual(pid, k, col, need=3):
            d = byp[pid]; d = d[d.k < k].tail(N)
            return d[col].mean() if len(d) >= need else np.nan

        def line(pid, k, col):
            d = byp[pid]; d = d[d.k == k]
            return float(d[col].iloc[0]) if len(d) else None

        for k in range(3, len(games)):
            if k not in tm.index:
                continue
            for pos, (use, yds, mu, my) in TOP.items():
                best = None
                for pid, d in byp.items():
                    if pos_of[pid] != pos:
                        continue
                    prior = d[d.k < k]
                    if len(prior) < 3 or prior.k.max() < k - MAX_MISSED:
                        continue
                    u = prior.tail(N)[use].mean()
                    if best is None or u > best[1]:
                        best = (pid, u, prior.tail(N)[yds].mean(), prior.tail(N).k.tolist(), prior.k.max())
                if best is None or best[1] < mu or best[2] < my:
                    continue
                top, tu, ty, W, last = best
                W = [w for w in W if w in tm.index]
                played = line(top, k, use) is not None
                base = tm.loc[W].mean()
                qb_usual = qb.reindex(W).mode()
                same_qb = bool(len(qb_usual) and k in qb.index and qb.loc[k] == qb_usual.iloc[0]
                               and (qb.reindex(W) == qb_usual.iloc[0]).sum() >= len(W) - 1)
                r = dict(season=season, week=int(tg[tg.game_id == games[k]].week.iloc[0]), game_id=games[k], team=team,
                         pos=pos, top=name[top], out=not played, nth_missed=(k - last) if not played else 0,
                         same_qb=same_qb, top_use_usual=tu, top_yds_usual=ty,
                         top_yds=line(top, k, yds) if played else np.nan,
                         pts=tm.pts[k], pts_usual=base.pts, tot=tm.tot[k], tot_usual=base.tot,
                         pass_yds=tm.pass_yds[k], pass_usual=base.pass_yds, rush_yds=tm.rush_yds[k], rush_usual=base.rush_yds)
                # everyone else who played, ranked inside his own position by his own usual usage
                for opos, (ouse, oyds, _, _) in TOP.items():
                    here = [(pid, usual(pid, k, ouse, 2)) for pid in byp
                            if pos_of[pid] == opos and pid != top and line(pid, k, ouse) is not None]
                    here = sorted([h for h in here if not np.isnan(h[1])], key=lambda h: -h[1])
                    slots = here[:2] if opos == pos else here[:1]
                    for j, (pid, u) in enumerate(slots):
                        tag = (("next" if j == 0 else "next2") if opos == pos else f"lead{opos}")
                        r[f"{tag}_name"] = name[pid]; r[f"{tag}_yds"] = line(pid, k, oyds)
                        r[f"{tag}_yds_usual"] = usual(pid, k, oyds, 2); r[f"{tag}_use"] = line(pid, k, ouse)
                        r[f"{tag}_use_usual"] = u
                rows.append(r)
    d = pd.DataFrame(rows)
    if only and os.path.exists(OUTF):
        old = pd.read_parquet(OUTF); d = pd.concat([old[old.season != only], d], ignore_index=True)
    d.to_parquet(OUTF)
    print(f"saved {OUTF}: {len(d)} team-game spots, {int(d.out.sum())} with the top guy out")
    return d


def frac(mask, base):
    b = int(base.sum()); m = int((mask & base).sum())
    return f"{m} of {b} ({100 * m / b:.0f} in 100)" if b else "none"


def summary(d=None):
    d = pd.read_parquet(OUTF) if d is None else d
    d = d[d.same_qb]
    for pos in TOP:
        x = d[d.pos == pos]; o = x[x.out]; c = x[~x.out]
        print(f"\n=== Top {pos} out, same quarterback: {len(o)} games ({o.season.min()}-{o.season.max()}), "
              f"against {len(c)} games where he played ===")
        for lab, col, ucol in [("team points", "pts", "pts_usual"), ("team total yards", "tot", "tot_usual"),
                               ("team passing yards", "pass_yds", "pass_usual"), ("team rushing yards", "rush_yds", "rush_usual")]:
            for cut, w in [(1.0, "under its usual with him"), (0.8, "under 80% of its usual")]:
                print(f"  {lab} {w}: OUT {frac(o[col] < cut * o[ucol], o[ucol].notna())} | "
                      f"WITH HIM {frac(c[col] < cut * c[ucol], c[ucol].notna())}")
        ok = o.next_yds.notna() if "next_yds" in o else pd.Series(False, index=o.index)
        print(f"  next man reached the top guy's usual yards: {frac(o.next_yds >= o.top_yds_usual, ok)} | "
              f"the top guy himself, when he plays: {frac(c.top_yds >= c.top_yds_usual, c.top_yds.notna())}")
        print(f"  next man reached 75% of the top guy's usual: {frac(o.next_yds >= 0.75 * o.top_yds_usual, ok)} | "
              f"top guy himself: {frac(c.top_yds >= 0.75 * c.top_yds_usual, c.top_yds.notna())}")
        print(f"  next man reached half of the top guy's usual: {frac(o.next_yds >= 0.5 * o.top_yds_usual, ok)} | "
              f"top guy himself: {frac(c.top_yds >= 0.5 * c.top_yds_usual, c.top_yds.notna())}")
        tags = ["next", "next2"] + [f"lead{q}" for q in TOP if q != pos]
        for tag in tags:
            if f"{tag}_yds" not in x:
                continue
            lab = {"next": f"next {pos}", "next2": f"second next {pos}"}.get(tag, "lead " + tag[4:])
            oo = o[f"{tag}_yds_usual"] >= 20; cc = c[f"{tag}_yds_usual"] >= 20
            print(f"  {lab} over his own usual yards: OUT {frac(o[f'{tag}_yds'] > o[f'{tag}_yds_usual'], oo)} | "
                  f"WITH HIM {frac(c[f'{tag}_yds'] > c[f'{tag}_yds_usual'], cc)}")
            print(f"  {lab} at 1.5x his own usual or more: OUT {frac(o[f'{tag}_yds'] >= 1.5 * o[f'{tag}_yds_usual'], oo)} | "
                  f"WITH HIM {frac(c[f'{tag}_yds'] >= 1.5 * c[f'{tag}_yds_usual'], cc)}")
        f1 = o[o.nth_missed == 1]
        print(f"  first game without him only ({len(f1)} games): points under usual {frac(f1.pts < f1.pts_usual, f1.pts_usual.notna())}, "
              f"total yards under usual {frac(f1.tot < f1.tot_usual, f1.tot_usual.notna())}")


def rates(pos, d=None):
    """Counts in 100 for one spot, out games against games with him, same quarterback. For the card banner."""
    d = pd.read_parquet(OUTF) if d is None else d
    x = d[d.same_qb & (d.pos == pos)]; o = x[x.out]; c = x[~x.out]
    f = lambda m: int(round(100 * m.mean())) if len(m) else None
    return dict(n=len(o), pass_under=(f(o.pass_yds < o.pass_usual), f(c.pass_yds < c.pass_usual)),
                pass_80=(f(o.pass_yds < .8 * o.pass_usual), f(c.pass_yds < .8 * c.pass_usual)),
                rush_under=(f(o.rush_yds < o.rush_usual), f(c.rush_yds < c.rush_usual)),
                pts_under=(f(o.pts < o.pts_usual), f(c.pts < c.pts_usual)),
                next_top=(f(o.next_yds.dropna() >= o.top_yds_usual[o.next_yds.notna()]), f(c.top_yds >= c.top_yds_usual)),
                next_75=(f(o.next_yds.dropna() >= .75 * o.top_yds_usual[o.next_yds.notna()]), f(c.top_yds >= .75 * c.top_yds_usual)))


def banner(team, pos, name, use, yds, season):
    """Lines card.py prints when a team's top guy at a spot is out today."""
    r = rates(pos); unit = "rushing" if pos == "RB" else "passing"; k = "rush_under" if pos == "RB" else "pass_under"
    out = [f"  ** {team} TOP {pos} OUT: {name} (usual {use:.1f} {TOP[pos][0]}, {yds:.0f} yards a game). His line does not move to the next man.",
           f"     {r['n']} such games since {FIRST_SEASON}, same quarterback: next man reached the top guy's usual yards in {r['next_top'][0]} of 100 "
           f"(the top guy himself {r['next_top'][1]}), 75% of it in {r['next_75'][0]} ({r['next_75'][1]}); team {unit} yards under its usual in "
           f"{r[k][0]} of 100 ({r[k][1]} with him); team points under usual {r['pts_under'][0]} ({r['pts_under'][1]}).",
           f"     Card rule: no floor leg for the next man off the top slot's line, rate him on his own log; "
           + ("this team's passing floors one rung lower." if pos != "RB" else "no rushing floor for this team off the lead-back line.")]
    d = pd.read_parquet(OUTF); own = d[d.out & (d.team == team) & (d.season == season) & (d.pos == pos)].sort_values("week")
    for _, x in own.iterrows():
        out.append("     own game without him: " + one(x))
    return out


def similar(gid, team, pos, n=10):
    """Past games where an offense like this one was also missing its top guy at the spot, ranked by trait match."""
    import trait_match as tm
    now, best, hits, have, pool = tm.match(gid, team, top=1)
    d = pd.read_parquet(OUTF); d = d[d.out & (d.pos == pos)]
    m = pool.assign(pct=pool.n_match / pool.n_have).merge(d, left_on=["game_id", "offense"], right_on=["game_id", "team"], suffixes=("", "_o"))
    m = m[m.n_have >= 150].sort_values("pct", ascending=False).head(n)
    print(f"\n{team} without its top {pos}: the {len(m)} most similar past offenses that were also missing their top {pos}")
    for _, r in m.iterrows():
        print(f"  {r.pct:.0%} match ({int(r.n_match)}/{int(r.n_have)}) | " + one(r))
    if len(m):
        k = "rush" if pos == "RB" else "pass"
        ok = m.next_yds.notna()
        print(f"  of these {len(m)}: team {k}ing under its usual in {int((m[k + '_yds'] < m[k + '_usual']).sum())}, points under usual in "
              f"{int((m.pts < m.pts_usual).sum())}, next man reached 75% of the top guy's usual in "
              f"{int((m.next_yds[ok] >= .75 * m.top_yds_usual[ok]).sum())} of {int(ok.sum())}, his full usual in "
              f"{int((m.next_yds[ok] >= m.top_yds_usual[ok]).sum())}")
    return m


def one(r):
    nm = f"{r.get('next_name')} {r.get('next_yds', np.nan):.0f} (own usual {r.get('next_yds_usual', np.nan):.0f})" \
        if pd.notna(r.get("next_yds")) else "no next man"
    return (f"{r.game_id} {r.team} without {r.pos} {r.top} (usual {r.top_use_usual:.1f}/{r.top_yds_usual:.0f}), game {r.nth_missed} out"
            f"{'' if r.same_qb else ', QB CHANGED'} | points {r.pts:.0f} (usual {r.pts_usual:.0f}) | yards {r.tot:.0f} (usual {r.tot_usual:.0f}) | "
            f"pass {r.pass_yds:.0f} ({r.pass_usual:.0f}) rush {r.rush_yds:.0f} ({r.rush_usual:.0f}) | next man {nm}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if cmd == "build":
        if len(sys.argv) > 2:
            g0 = pd.read_csv(os.path.join(os.path.dirname(PROC), "raw", "games.csv"))
            yr = int(g0[g0.home_score.notna()].season.max()) if sys.argv[2] == "current" else int(sys.argv[2])
            d = build(yr); print(f"rebuilt {yr}: {int((d.season == yr).sum())} rows, {len(d)} in all")
        else:
            summary(build())
    elif cmd == "summary":
        summary()
    elif cmd == "recent":
        d = pd.read_parquet(OUTF); d = d[d.out].sort_values(["season", "week"]).tail(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
        for _, r in d.iterrows():
            print(one(r))
    elif cmd == "team":
        d = pd.read_parquet(OUTF); d = d[d.out & (d.team == sys.argv[2]) & (d.season == int(sys.argv[3]))]
        for _, r in d.sort_values("week").iterrows():
            print(one(r))
    elif cmd == "game":          # NFL_OUT="Name,Name" python3 src/topout.py game <game_id>
        import twins
        gid = sys.argv[2]; season = int(gid[:4]); week = int(gid.split("_")[1]); away, home = gid.split("_")[2:4]
        for team in (away, home):
            to = twins.top_out_roles(team, season, week)
            if not to:
                print(f"{team}: no top guy in NFL_OUT")
            for pos, (nm, u, y) in to.items():
                print("\n".join(banner(team, pos, nm, u, y, season)))
                similar(gid, team, pos)
    elif cmd == "check":
        p, g = load(); season = int(p.season.max())
        names = {x.strip() for x in sys.argv[2].split(",") if x.strip()}
        who = p[(p.season == season) & p.player_display_name.isin(names)].sort_values("week").groupby("player_display_name").team.last()
        for team in sorted(set(who)):
            for pos, (nm, u, y) in top_now(team, season, p, g).items():
                if nm in names:
                    print(f"{team}: top {pos} {nm} is OUT (usual {u:.1f} {TOP[pos][0]}, {y:.0f} yards)")
