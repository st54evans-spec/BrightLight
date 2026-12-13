# Top-target study: when a team's top tight end or top wide receiver is held well under his own
# recent line, why it happened and which teammate picked up the ball. Game by game, no pooling.
#
#   python3 src/shutdown.py build                 -> data/processed/top_target_games.parquet (+ gainers)
#   python3 src/shutdown.py player "Travis Kelce" -> his game log as the top guy
#   python3 src/shutdown.py defense LA 2026       -> every top TE / top WR that defense faced
#   python3 src/shutdown.py week 2026 13          -> upcoming games: top guys vs the defense's log
#
# Definitions (each player against his own last 4 games, tight ends with tight ends, receivers with receivers):
#   top guy    = the TE (or WR) on his team with the most targets over his last 4 games, and at least
#                TE: 5.5 targets and 40 yards a game, WR: 7.5 targets and 60 yards a game
#   shut down  = played 60%+ of the snaps and finished at half his last-4 yards or less
#   why        = pass game down (team pass yards 70% or less of its last 4)
#                targets taken away (his targets 60% or less of his last 4)
#                targets there, no yards (targets held up, yards did not)
import os, sys, glob
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROC = os.path.join(ROOT, "data", "processed"); RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(PROC, "top_target_games.parquet"); OUTG = os.path.join(PROC, "top_target_gainers.parquet")
FIRST_SEASON = 2012                      # snap counts start here, needed to know he actually played
TOP = {"TE": (5.5, 40.0), "WR": (7.5, 60.0)}
N = 4


def load():
    cols = ["player_id", "player_name", "player_display_name", "position", "season", "week", "season_type", "game_id",
            "team", "opponent_team", "gameday", "targets", "receptions", "receiving_yards", "receiving_tds",
            "receiving_air_yards", "carries", "offense_pct", "re_contested", "re_drops", "passing_yards", "attempts",
            "sacks_suffered", "qb_n", "qb_blitz_n", "pfrpass_times_pressured", "pfrpass_times_blitzed"]
    p = pd.read_parquet(os.path.join(PROC, "player_games.parquet"), columns=cols)
    p = p[p.season >= FIRST_SEASON - 1].copy()
    for c in ("targets", "receptions", "receiving_yards", "receiving_tds", "receiving_air_yards", "carries"):
        p[c] = p[c].fillna(0)
    return p.sort_values(["season", "week"]).reset_index(drop=True)


def team_games(p):
    q = p[p.attempts.fillna(0) > 0]
    t = q.groupby(["game_id", "team", "opponent_team", "season", "week"], as_index=False).agg(
        pass_yds=("passing_yards", "sum"), att=("attempts", "sum"), sacks=("sacks_suffered", "sum"),
        qb_n=("qb_n", "sum"), blitz_n=("qb_blitz_n", lambda s: s.sum(min_count=1)),
        press=("pfrpass_times_pressured", lambda s: s.sum(min_count=1)))
    t["drop"] = t.att + t.sacks.fillna(0)
    t["blitz_rate"] = t.blitz_n / t.qb_n
    t["press_rate"] = t.press / t["drop"]
    t = t.sort_values(["season", "week"])
    t["pass_prior"] = t.groupby("team").pass_yds.transform(lambda s: s.shift(1).rolling(N, min_periods=3).mean())
    # what this defense usually does, from its own previous 4 games
    for c in ("blitz_rate", "press_rate"):
        t["def_" + c + "_prior"] = t.groupby("opponent_team")[c].transform(
            lambda s: s.shift(1).rolling(N, min_periods=3).mean())
    return t


def rushers():
    """Per defense-game: share of pass plays with 3 or fewer rushers (extra men in coverage). FTN charting, 2022+."""
    out = []
    for f in sorted(glob.glob(os.path.join(RAW, "ftn", "*.csv"))):
        y = int(os.path.basename(f)[:4])
        ft = pd.read_csv(f, usecols=["nflverse_game_id", "nflverse_play_id", "n_pass_rushers", "n_blitzers"])
        pb = pd.read_parquet(os.path.join(RAW, "pbp", f"{y}.parquet"),
                             columns=["game_id", "play_id", "posteam", "pass_attempt", "sack", "qb_scramble"])
        pb = pb[(pb.pass_attempt == 1) | (pb.sack == 1)]
        m = pb.merge(ft, left_on=["game_id", "play_id"], right_on=["nflverse_game_id", "nflverse_play_id"])
        m = m[m.n_pass_rushers > 0]
        g = m.groupby(["game_id", "posteam"]).agg(rush3=("n_pass_rushers", lambda s: (s <= 3).mean()),
                                                  rush_avg=("n_pass_rushers", "mean")).reset_index()
        out.append(g.rename(columns={"posteam": "team"}))
    return pd.concat(out) if out else pd.DataFrame(columns=["game_id", "team", "rush3", "rush_avg"])


def breakups(events):
    """Defenders credited with a pass defended on throws to the top guy, from play by play."""
    res = {}
    for y, e in events.groupby("season"):
        f = os.path.join(RAW, "pbp", f"{y}.parquet")
        if not os.path.exists(f):
            continue
        pb = pd.read_parquet(f, columns=["game_id", "receiver_player_id", "pass_defense_1_player_name",
                                         "interception_player_name"])
        pb = pb[pb.receiver_player_id.notna()]
        pb["who"] = pb.pass_defense_1_player_name.fillna(pb.interception_player_name)
        pb = pb[pb.who.notna()]
        k = pb.groupby(["game_id", "receiver_player_id"]).who.agg(lambda s: ", ".join(sorted(set(s))))
        res.update(k.to_dict())
    return res


def build():
    p = load()
    r = p[p.position.isin(["WR", "TE", "RB", "FB"]) & ((p.targets > 0) | (p.carries > 0) | (p.offense_pct.fillna(0) > 0))].copy()
    g = r.groupby("player_id")
    for c in ("targets", "receiving_yards", "receptions", "receiving_air_yards", "offense_pct"):
        r["pr_" + c] = g[c].transform(lambda s: s.shift(1).rolling(N, min_periods=3).mean())
    r["pr_n"] = g.targets.transform(lambda s: s.shift(1).rolling(N, min_periods=3).count())
    # rank within position on the team for this game, by what each man had been getting coming in
    r["rk"] = r.groupby(["game_id", "team", "position"]).pr_targets.rank(ascending=False, method="first")
    r["role"] = np.where(r.rk.isna(), r.position + " new", r.position + r.rk.fillna(0).astype(int).astype(str))
    t = team_games(p).merge(rushers(), on=["game_id", "team"], how="left")
    r = r.merge(t[["game_id", "team", "pass_yds", "pass_prior", "blitz_rate", "press_rate",
                   "def_blitz_rate_prior", "def_press_rate_prior", "rush3", "rush_avg"]], on=["game_id", "team"], how="left")
    ev = []
    for pos, (mt, my) in TOP.items():
        x = r[(r.position == pos) & (r.rk == 1) & (r.pr_targets >= mt) & (r.pr_receiving_yards >= my)
              & (r.season >= FIRST_SEASON)].copy()
        ev.append(x)
    e = pd.concat(ev)
    e = e[e.offense_pct.isna() | (e.offense_pct >= 0.6)].copy()       # he played
    e["yr"] = e.receiving_yards / e.pr_receiving_yards
    e["tr"] = e.targets / e.pr_targets
    e["passr"] = e.pass_yds / e.pass_prior
    e["verdict"] = np.where(e.yr <= 0.5, "SHUT DOWN", np.where(e.yr >= 1.0, "hit", "under"))
    e["why"] = np.where(e.verdict != "SHUT DOWN", "",
                        np.where(e.passr <= 0.7, "pass game down",
                                 np.where(e.tr <= 0.6, "targets taken away", "targets there, no yards")))
    e["adot"] = np.where(e.targets > 0, e.receiving_air_yards / e.targets.replace(0, np.nan), np.nan)
    e["pr_adot"] = e.pr_receiving_air_yards / e.pr_targets
    bk = breakups(e)
    e["broke_up_by"] = [bk.get((a, b), "") for a, b in zip(e.game_id, e.player_id)]
    # where the ball went: every teammate's targets against his own last 4
    keys = e[["game_id", "team", "player_id"]].rename(columns={"player_id": "top_id"})
    m = r.merge(keys, on=["game_id", "team"])
    m = m[m.player_id != m.top_id].copy()
    m["gain"] = m.targets - m.pr_targets.fillna(0)
    m = m[m.targets > 0]
    gn = m[["game_id", "team", "top_id", "player_display_name", "position", "role", "targets", "receptions",
            "receiving_yards", "receiving_tds", "pr_targets", "pr_receiving_yards", "gain"]]
    keep = ["game_id", "season", "week", "team", "opponent_team", "player_id", "player_display_name", "position",
            "targets", "receptions", "receiving_yards", "receiving_tds", "pr_targets", "pr_receiving_yards", "pr_receptions",
            "offense_pct", "yr", "tr", "pass_yds", "pass_prior", "passr", "verdict", "why", "adot", "pr_adot",
            "re_contested", "re_drops", "blitz_rate", "def_blitz_rate_prior", "press_rate", "def_press_rate_prior",
            "rush3", "rush_avg", "broke_up_by"]
    e[keep].sort_values(["season", "week"]).to_parquet(OUT, index=False)
    gn.to_parquet(OUTG, index=False)
    print(f"top-guy games: {len(e)} ({(e.position=='TE').sum()} TE, {(e.position=='WR').sum()} WR), "
          f"shut down: {(e.verdict=='SHUT DOWN').sum()}, seasons {e.season.min()}-{e.season.max()}")


def gainers(gn, gid, team, top_id, k=3):
    x = gn[(gn.game_id == gid) & (gn.team == team) & (gn.top_id == top_id)].sort_values("gain", ascending=False)
    return [f"{a.player_display_name} ({a.role}) {a.targets:.0f} tgt, {a.receptions:.0f}/{a.receiving_yards:.0f}"
            f"{' TD' if a.receiving_tds else ''} [usual {a.pr_targets:.1f} tgt]" if pd.notna(a.pr_targets) else
            f"{a.player_display_name} ({a.role}) {a.targets:.0f} tgt, {a.receptions:.0f}/{a.receiving_yards:.0f}"
            f"{' TD' if a.receiving_tds else ''} [no recent games]"
            for a in x.head(k).itertuples() if a.gain >= 1.5]


def line(a, gn, show_def=True):
    pct = lambda v: "n/a" if pd.isna(v) else f"{v:.0%}"
    s = (f"{a.game_id} {a.team} vs {a.opponent_team} | {a.player_display_name} ({a.position}) "
         f"{a.receptions:.0f}/{a.receiving_yards:.0f} on {a.targets:.0f} tgt"
         f"{' TD' if a.receiving_tds else ''} | usual {a.pr_receptions:.1f}/{a.pr_receiving_yards:.0f} on {a.pr_targets:.1f} | "
         f"{a.verdict}{' - ' + a.why if a.why else ''}")
    d = (f"      team pass {a.pass_yds:.0f} (usual {a.pass_prior:.0f}) | depth of his targets {a.adot:.1f} (usual {a.pr_adot:.1f})"
         f" | blitz {pct(a.blitz_rate)} (defense usual {pct(a.def_blitz_rate_prior)})"
         f" | pressure {pct(a.press_rate)} (usual {pct(a.def_press_rate_prior)}) | 3-man rush {pct(a.rush3)}"
         f"{' | broken up by ' + a.broke_up_by if a.broke_up_by else ''}")
    g = gainers(gn, a.game_id, a.team, a.player_id)
    return s + ("\n" + d if show_def else "") + ("\n      ball went to: " + "; ".join(g) if g else "\n      ball went to: nobody gained 1.5+ targets")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        return build()
    e = pd.read_parquet(OUT); gn = pd.read_parquet(OUTG)
    if cmd == "player":
        x = e[e.player_display_name == sys.argv[2]]
        if len(sys.argv) > 3:
            x = x[x.season >= int(sys.argv[3])]
        for a in x.itertuples():
            print(line(a, gn))
    elif cmd == "defense":
        team, season = sys.argv[2], int(sys.argv[3])
        for pos in ("TE", "WR"):
            x = e[(e.opponent_team == team) & (e.season == season) & (e.position == pos)]
            print(f"\n{team} defense {season} against top {pos}s: {len(x)} games, shut down {(x.verdict=='SHUT DOWN').sum()}, "
                  f"under {(x.verdict=='under').sum()}, hit {(x.verdict=='hit').sum()}")
            for a in x.itertuples():
                print(line(a, gn))
    elif cmd == "week":
        season, week = int(sys.argv[2]), int(sys.argv[3])
        week_report(e, gn, season, week)


def current_top(p, team, season, week):
    """The team's top TE and top WR going into this week, from each man's last 4 games."""
    x = p[(p.team == team) & (p.season == season) & (p.week < week) & p.position.isin(["TE", "WR"])]
    last = sorted(x.week.unique())[-N:]
    out = {}
    for pos, (mt, my) in TOP.items():
        y = x[(x.position == pos) & x.week.isin(last)].groupby(["player_id", "player_display_name"]).agg(
            n=("targets", "size"), tg=("targets", "mean"), yd=("receiving_yards", "mean"), rc=("receptions", "mean"),
            lastwk=("week", "max")).reset_index().sort_values("tg", ascending=False)
        y = y[(y.n >= 2) & (y.lastwk == last[-1])] if len(last) else y
        if len(y) and y.iloc[0].tg >= mt and y.iloc[0].yd >= my:
            out[pos] = y.iloc[0]
    return out


# Pre-game flags for a top tight end. Each one alone moved the shut-down count a little in 2018-2026
# (about 22 in 100 with none, 34 in 100 with two, 43 in 100 with three or more); none is a lock.
def te_flags(cell):
    f = []
    v = lambda k: cell.get(k) if pd.notna(cell.get(k)) else None
    if v("def_S1_rating_allowed") is not None and v("def_S1_rating_allowed") >= 80:
        f.append(f"coverage safety {cell.get('def_S1_player_display_name')} ({v('def_S1_rating_allowed'):.0f})")
    if v("def_LB1_rating_allowed") is not None and v("def_LB1_rating_allowed") >= 77:
        f.append(f"coverage linebacker {cell.get('def_LB1_player_display_name')} ({v('def_LB1_rating_allowed'):.0f})")
    if v("def_EDGE2_pressure_rate") is not None and v("def_EDGE2_pressure_rate") >= 76:
        f.append(f"second edge rusher {cell.get('def_EDGE2_player_display_name')} ({v('def_EDGE2_pressure_rate'):.0f})")
    if v("wind") is not None and v("wind") >= 12:
        f.append(f"wind {v('wind'):.0f}")
    if v("off_TE1_target_share") is not None and v("off_TE1_target_share") < 88:
        f.append(f"his share of the targets is not dominant ({v('off_TE1_target_share'):.0f})")
    return f


def week_report(e, gn, season, week):
    g = pd.read_csv(os.path.join(RAW, "games.csv"))
    g = g[(g.season == season) & (g.week == week) & g.home_score.isna()]
    p = load()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import twins
    cells = twins.load(); flags = {}
    for gid in g.game_id:
        try:
            for _, c in twins.upcoming_cell(cells, gid).iterrows():
                flags[c.offense] = te_flags(c)
        except Exception as ex:
            print(f"no upcoming cell for {gid}: {ex}")
    for a in g.itertuples():
        print(f"\n=== {a.game_id}  {a.away_team} at {a.home_team}  {a.weekday} {a.gametime} ===")
        for team, opp in ((a.away_team, a.home_team), (a.home_team, a.away_team)):
            for pos, t in current_top(p, team, season, week).items():
                x = e[(e.opponent_team == opp) & (e.season == season) & (e.position == pos)]
                own = e[(e.player_id == t.player_id) & (e.season == season)]
                print(f"\n{team} top {pos}: {t.player_display_name}, last {int(t.n)} games {t.rc:.1f}/{t.yd:.0f} on {t.tg:.1f} tgt"
                      f" | {opp} defense vs top {pos}s this season: {len(x)} games, shut down {(x.verdict=='SHUT DOWN').sum()},"
                      f" under {(x.verdict=='under').sum()}, hit {(x.verdict=='hit').sum()}")
                if pos == "TE":
                    fl = flags.get(team, [])
                    print(f"   flags against him: {len(fl)} of 5" + (" - " + "; ".join(fl) if fl else ""))
                for b in x.itertuples():
                    print("   D: " + line(b, gn, show_def=False).replace("\n", "\n   "))
                sd = own[own.verdict == "SHUT DOWN"]
                print(f"   {t.player_display_name} as the top guy this season: {len(own)} games, shut down {len(sd)}")
                for b in sd.itertuples():
                    print("   P: " + line(b, gn, show_def=False).replace("\n", "\n   "))


if __name__ == "__main__":
    main()
