"""Weekly player profile tracker: every NFL player, every info bracket, every week.

For each week it writes one profile row per rostered player, sorted into brackets
(identity, body, background, career, contract, roster, health, depth role, usage,
production, team, game). It then marks every field that changed since the week
before, and after the games grades each player's line against his own games and
against the changes that came into the week.

Nothing is averaged. A player's game is placed among his own games this season
("4th best of 13") and every change is listed by name.

  python3 src/profiles.py fetch                 download the free source files (nflverse)
  python3 src/profiles.py snapshot SEASON WEEK  profile of every player going into WEEK
  python3 src/profiles.py changes  SEASON WEEK  what changed since WEEK-1, by bracket
  python3 src/profiles.py grade    SEASON WEEK  after the games: line vs own games and vs changes
  python3 src/profiles.py all      SEASON [FIRST LAST]   every step for a range of weeks
  python3 src/profiles.py player   SEASON NAME  one player's full card, week by week
  python3 src/profiles.py check    SEASON       mid-week check: everyone as of today vs the last check

High school and birthplace come from data/profiles/background.csv (gsis_id, pfr_id,
high_school, hs_state, birthplace), filled by src/background.py.
"""
import os, sys, urllib.request
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "prof")
PROF = os.path.join(ROOT, "data", "profiles")
RES = os.path.join(ROOT, "results", "profiles")
B = "https://github.com/nflverse/nflverse-data/releases/download"
GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"

# Football regions that produce the most NFL players; used as a background trait only.
HOTBED = {"TX", "FL", "CA", "GA", "LA", "AL", "OH", "MS", "SC", "NC", "PA", "VA"}
WARM = {"FL", "TX", "CA", "AZ", "LA", "GA", "AL", "MS", "SC", "HI", "NV"}

# Each bracket and the fields in it. Changes are reported bracket by bracket.
BRACKETS = {
    "identity": ["name", "team", "position", "jersey"],
    "body": ["age", "height_in", "weight_lb"],
    "background": ["birthplace", "high_school", "hs_state", "hs_region", "hs_count", "hs_same_state_as_birth",
                   "college", "colleges", "juco", "hs_to_college", "college_conf", "nickname", "throws",
                   "draft", "draft_age", "forty", "vertical", "broad_jump", "bench", "cone", "shuttle"],
    "honors": ["career_av", "av_rank", "honors", "last_transaction"],
    "career": ["years_exp", "rookie_season", "nfl_teams", "contracts_signed"],
    "contract": ["contract_apy_m", "contract_gtd_m", "contract_signed", "contract_years",
                 "contract_type", "contract_year", "cap_pct"],
    "roster": ["roster_status"],
    "health": ["injury_status", "injury", "practice_status"],
    "depth": ["depth_slot", "depth_rank"],
    "usage": ["last_snap_pct", "snap_pcts_last3", "last_targets", "last_carries",
              "last_target_share", "games_played"],
    "production": ["last_line", "season_best", "season_worst"],
    "team": ["team_qb_last", "head_coach", "team_record"],
    "game": ["opponent", "home_away", "kickoff", "roof", "surface", "stadium", "rest_days",
             "div_game", "spread_for_team", "total_line"],
}
FIELDS = [f for fs in BRACKETS.values() for f in fs]
BRACKET_OF = {f: b for b, fs in BRACKETS.items() for f in fs}


# ---------------------------------------------------------------- data

def fetch(season):
    os.makedirs(RAW, exist_ok=True)
    jobs = [("players/players.csv", "players.csv"),
            (f"weekly_rosters/roster_weekly_{season}.csv", f"roster_weekly_{season}.csv"),
            (f"depth_charts/depth_charts_{season}.csv", f"depth_charts_{season}.csv"),
            (f"injuries/injuries_{season}.csv", f"injuries_{season}.csv"),
            (f"stats_player/stats_player_week_{season}.csv", f"stats_player_week_{season}.csv"),
            (f"snap_counts/snap_counts_{season}.csv", f"snap_counts_{season}.csv"),
            ("contracts/historical_contracts.parquet", "contracts.parquet"),
            ("combine/combine.csv", "combine.csv"),
            ("draft_picks/draft_picks.csv", "draft_picks.csv")]
    for url, name in jobs:
        urllib.request.urlretrieve(f"{B}/{url}", os.path.join(RAW, name))
        print("got", name)
    urllib.request.urlretrieve(GAMES_URL, os.path.join(RAW, "games.csv"))
    print("got games.csv")


def rd(name, **kw):
    return pd.read_csv(os.path.join(RAW, name), low_memory=False, **kw)


class Data:
    def __init__(self, season):
        self.season = season
        self.players = rd("players.csv").set_index("gsis_id")
        self.roster = rd(f"roster_weekly_{season}.csv")
        self.roster = self.roster[self.roster.gsis_id.notna()]
        self.depth = rd(f"depth_charts_{season}.csv")
        self.depth["day"] = self.depth.dt.str[:10]
        self.inj = rd(f"injuries_{season}.csv")
        self.stats = rd(f"stats_player_week_{season}.csv")
        self.stats = self.stats[self.stats.season_type == "REG"]
        self.snaps = rd(f"snap_counts_{season}.csv")
        self.combine = rd("combine.csv")
        self.games = rd("games.csv")
        self.games = self.games[(self.games.season == season) & (self.games.game_type == "REG")]
        c = pd.read_parquet(os.path.join(RAW, "contracts.parquet"))
        self.contracts = c[c.gsis_id.notna()]
        bg = os.path.join(PROF, "background.csv")
        self.bg = pd.read_csv(bg).drop_duplicates("gsis_id").set_index("gsis_id") if os.path.exists(bg) else pd.DataFrame()
        # pfr id per gsis id, to join snap counts and combine
        self.pfr = self.players.pfr_id.dropna()
        self.gsis_of_pfr = {v: k for k, v in self.pfr.items()}


# ---------------------------------------------------------------- helpers

def first_kick(d, week):
    g = d.games[d.games.week == week]
    return g.gameday.min() if len(g) else None


def depth_asof(d, day):
    """Last depth chart published before `day` (the morning of the week's first game)."""
    days = sorted(d.depth.day.unique())
    prior = [x for x in days if x < day] or days[:1]
    last = prior[-1]
    dc = d.depth[d.depth.day == last]
    dc = dc[dc.dt == dc.dt.max()]
    dc = dc.sort_values(["pos_rank"])
    out = {}
    for gid, grp in dc[dc.gsis_id.notna()].groupby("gsis_id"):
        r = grp.iloc[0]
        out[gid] = (f"{r.pos_abb}", int(r.pos_rank))
    return out, last


def line_for(pos, r):
    """Box-score line in the stats that matter for the position."""
    def i(x):
        v = r.get(x, 0)
        return 0 if pd.isna(v) else int(v)
    if pos == "QB":
        s = f"{i('completions')}/{i('attempts')} {i('passing_yards')} yds {i('passing_tds')} TD {i('passing_interceptions')} INT"
        if i("carries"):
            s += f", {i('carries')}-{i('rushing_yards')} rush"
        return s
    if pos in ("RB", "FB"):
        return f"{i('carries')}-{i('rushing_yards')} rush {i('rushing_tds')} TD, {i('receptions')}/{i('targets')}-{i('receiving_yards')} rec"
    if pos in ("WR", "TE"):
        s = f"{i('receptions')}/{i('targets')} {i('receiving_yards')} yds {i('receiving_tds')} TD"
        if i("carries"):
            s += f", {i('carries')}-{i('rushing_yards')} rush"
        return s
    if pos == "K":
        return f"FG {i('fg_made')}/{i('fg_att')}, XP {i('pat_made')}/{i('pat_att')}"
    if pos == "P":
        return f"{i('pt_att')} punts {i('pt_yards')} yds"
    t = i("def_tackles_solo") + i("def_tackle_assists")
    s = f"{t} tkl"
    for k, lab in [("def_sacks", "sk"), ("def_qb_hits", "QBH"), ("def_tackles_for_loss", "TFL"),
                   ("def_interceptions", "INT"), ("def_pass_defended", "PD"), ("def_fumbles_forced", "FF")]:
        v = r.get(k, 0)
        if not pd.isna(v) and v:
            s += f", {v:g} {lab}"
    return s


def key_stat(pos, r):
    """One number per game used to place a game among the player's own games."""
    g = lambda x: 0 if pd.isna(r.get(x, 0)) else float(r.get(x, 0))
    if pos == "QB":
        return g("passing_yards") + g("rushing_yards") + 20 * (g("passing_tds") + g("rushing_tds")) - 25 * g("passing_interceptions")
    if pos in ("RB", "FB", "WR", "TE"):
        return g("rushing_yards") + g("receiving_yards") + 20 * (g("rushing_tds") + g("receiving_tds"))
    if pos == "K":
        return 3 * g("fg_made") + g("pat_made")
    if pos == "P":
        return g("pt_net_yards")
    return g("def_tackles_solo") + g("def_tackle_assists") + 4 * g("def_sacks") + g("def_qb_hits") + 2 * g("def_tackles_for_loss") \
        + 5 * g("def_interceptions") + 2 * g("def_pass_defended") + 4 * g("def_fumbles_forced")


KEY_NAME = {"QB": "pass+rush yds, +20/TD, -25/INT", "RB": "scrimmage yds +20/TD", "WR": "scrimmage yds +20/TD",
            "TE": "scrimmage yds +20/TD", "K": "points", "P": "net punt yds"}


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# Home state of the bigger college programs, to tell "stayed home" from "left home" for college.
COLLEGE_STATE = {"Alabama": "AL", "Auburn": "AL", "UAB": "AL", "Georgia": "GA", "Georgia Tech": "GA", "LSU": "LA", "Tulane": "LA",
    "Florida": "FL", "Florida State": "FL", "Miami": "FL", "Miami (FL)": "FL", "UCF": "FL", "South Florida": "FL", "Florida Atlantic": "FL",
    "Texas": "TX", "Texas A&M": "TX", "TCU": "TX", "Baylor": "TX", "Texas Tech": "TX", "Houston": "TX", "SMU": "TX", "Rice": "TX", "North Texas": "TX", "UTSA": "TX",
    "Ohio State": "OH", "Cincinnati": "OH", "Toledo": "OH", "Bowling Green": "OH", "Kent State": "OH", "Akron": "OH", "Miami (OH)": "OH", "Ohio": "OH",
    "Michigan": "MI", "Michigan State": "MI", "Western Michigan": "MI", "Central Michigan": "MI", "Eastern Michigan": "MI",
    "USC": "CA", "UCLA": "CA", "California": "CA", "Stanford": "CA", "San Diego State": "CA", "Fresno State": "CA", "San Jose State": "CA",
    "Oregon": "OR", "Oregon State": "OR", "Washington": "WA", "Washington State": "WA", "Penn State": "PA", "Pittsburgh": "PA", "Temple": "PA",
    "Clemson": "SC", "South Carolina": "SC", "North Carolina": "NC", "NC State": "NC", "North Carolina State": "NC", "Duke": "NC", "Wake Forest": "NC", "App State": "NC", "Appalachian State": "NC",
    "Tennessee": "TN", "Vanderbilt": "TN", "Memphis": "TN", "Kentucky": "KY", "Louisville": "KY", "Mississippi": "MS", "Ole Miss": "MS", "Mississippi State": "MS", "Southern Miss": "MS", "Jackson State": "MS",
    "Arkansas": "AR", "Missouri": "MO", "Oklahoma": "OK", "Oklahoma State": "OK", "Kansas": "KS", "Kansas State": "KS", "Iowa": "IA", "Iowa State": "IA",
    "Nebraska": "NE", "Wisconsin": "WI", "Minnesota": "MN", "Illinois": "IL", "Northwestern": "IL", "Notre Dame": "IN", "Purdue": "IN", "Indiana": "IN",
    "Maryland": "MD", "Virginia": "VA", "Virginia Tech": "VA", "West Virginia": "WV", "Boston College": "MA", "Syracuse": "NY", "Buffalo": "NY", "Rutgers": "NJ",
    "Arizona": "AZ", "Arizona State": "AZ", "Utah": "UT", "Utah State": "UT", "BYU": "UT", "Colorado": "CO", "Colorado State": "CO", "Air Force": "CO",
    "Boise State": "ID", "Nevada": "NV", "UNLV": "NV", "Wyoming": "WY", "Hawaii": "HI", "New Mexico": "NM", "Tulsa": "OK", "Marshall": "WV", "Connecticut": "CT", "Navy": "MD", "Army": "NY"}


def hs_to_college(hs_state, college):
    if not isinstance(hs_state, str) or not isinstance(college, str):
        return None
    cs = COLLEGE_STATE.get(college)
    if not cs:
        return None
    return "stayed in home state" if cs == hs_state else f"left home ({hs_state} to {cs})"


def contract_row(d, gid, season):
    c = d.contracts[d.contracts.gsis_id == gid]
    if c.empty:
        return {}
    cur = c[c.is_active == True]
    r = (cur if len(cur) else c).sort_values("year_signed").iloc[-1]
    teams = set()
    for h in c.contract_history.iloc[0] if c.contract_history.iloc[0] is not None else []:
        teams.add(h.get("team"))
    last_year = int(r.year_signed + r.years - 1) if not pd.isna(r.years) else None
    ctype = None
    hist = r.contract_history if r.contract_history is not None else []
    for h in hist:
        if h.get("year_signed") == r.year_signed:
            ctype = h.get("contract_type")
    return {
        "contract_apy_m": round(float(r.apy), 2) if not pd.isna(r.apy) else None,
        "contract_gtd_m": round(float(r.guaranteed), 2) if not pd.isna(r.guaranteed) else None,
        "contract_signed": int(r.year_signed) if not pd.isna(r.year_signed) else None,
        "contract_years": int(r.years) if not pd.isna(r.years) else None,
        "contract_type": ctype,
        "contract_year": "yes" if last_year == season else ("no" if last_year else None),
        "cap_pct": round(float(r.apy_cap_pct) * 100, 1) if not pd.isna(r.apy_cap_pct) else None,
        "nfl_teams": len([t for t in teams if t]) or None,
        "contracts_signed": len(hist) or None,
    }


# ---------------------------------------------------------------- snapshot

def snapshot(d, week, save=True, asof=None):
    """asof: a YYYY-MM-DD day for a mid-week check (depth chart as of that morning); default is
    the morning of the week's first game."""
    season = d.season
    day = asof or first_kick(d, week)
    # each team's latest roster up to this week (a team on bye has no roster rows that week)
    rr = d.roster[d.roster.week <= week]
    if rr.empty:
        rr = d.roster
    lastwk = rr.groupby("team").week.max()
    ros = rr[rr.week == rr.team.map(lastwk)]
    ros = ros.sort_values("week").drop_duplicates("gsis_id", keep="last")
    dep, dep_day = depth_asof(d, day) if day else ({}, None)
    # injury report: a team on bye files none, so carry its latest earlier report forward
    ii = d.inj[d.inj.week <= week]
    iwk = ii.groupby("team").week.max()
    inj = ii[ii.week == ii.team.map(iwk)].drop_duplicates("gsis_id", keep="last").set_index("gsis_id")
    prior = d.stats[d.stats.week < week]
    snaps = d.snaps[(d.snaps.week < week) & (d.snaps.game_type == "REG")]
    games = d.games
    wk_games = games[games.week == week]

    # team context going into the week
    team_ctx = {}
    for t in ros.team.unique():
        tg = games[((games.home_team == t) | (games.away_team == t)) & (games.week < week) & games.result.notna()].sort_values("week")
        w = l = ti = 0
        for _, g in tg.iterrows():
            m = g.result if g.home_team == t else -g.result
            w += m > 0; l += m < 0; ti += m == 0
        qb = None
        if len(tg):
            g = tg.iloc[-1]
            qb = g.home_qb_name if g.home_team == t else g.away_qb_name
        nxt = wk_games[(wk_games.home_team == t) | (wk_games.away_team == t)]
        gc = {}
        if len(nxt):
            g = nxt.iloc[0]
            home = g.home_team == t
            gc = {"opponent": g.away_team if home else g.home_team, "home_away": "home" if home else "away",
                  "kickoff": f"{g.weekday} {g.gameday} {g.gametime}", "roof": g.roof, "surface": g.surface,
                  "stadium": g.stadium, "rest_days": g.home_rest if home else g.away_rest,
                  "div_game": "yes" if g.div_game == 1 else "no",
                  "spread_for_team": (-g.spread_line if home else g.spread_line) if not pd.isna(g.spread_line) else None,
                  "total_line": g.total_line, "head_coach": g.home_coach if home else g.away_coach,
                  "game_id": g.game_id}
        else:
            gc = {"opponent": "BYE"}
        team_ctx[t] = {"team_qb_last": qb, "team_record": f"{w}-{l}" + (f"-{ti}" if ti else ""), **gc}

    rows = []
    for _, r in ros.iterrows():
        gid = r.gsis_id
        p = d.players.loc[gid] if gid in d.players.index else pd.Series(dtype=object)
        pos = r.position
        bd = pd.to_datetime(r.birth_date if not pd.isna(r.birth_date) else p.get("birth_date"), errors="coerce")
        ref = pd.to_datetime(day) if day else pd.Timestamp.today()
        age = round((ref - bd).days / 365.25, 1) if not pd.isna(bd) else None
        pfr = p.get("pfr_id") if len(p) else None
        cmb = d.combine[d.combine.pfr_id == pfr] if isinstance(pfr, str) else d.combine.iloc[0:0]
        cmb = cmb.iloc[-1] if len(cmb) else {}
        dy, dr, dp, dt_ = p.get("draft_year"), p.get("draft_round"), p.get("draft_pick"), p.get("draft_team")
        draft = f"{int(dy)} rd {int(dr)} pick {int(dp)} {dt_}" if not pd.isna(dr) and not pd.isna(dy) else (
            f"undrafted ({int(p.get('rookie_season'))})" if not pd.isna(p.get("rookie_season", np.nan)) else "undrafted")
        draft_age = None
        if not pd.isna(dy) and not pd.isna(bd):
            draft_age = round((pd.Timestamp(int(dy), 4, 25) - bd).days / 365.25, 1)
        b = d.bg.loc[gid] if gid in d.bg.index else {}
        hs_state = b.get("hs_state") if len(b) else None
        hs_region = None
        if isinstance(hs_state, str):
            hs_region = ("hotbed" if hs_state in HOTBED else "other") + ("/warm" if hs_state in WARM else "/cold")

        ps = prior[prior.player_id == gid].sort_values("week")
        pfr_s = snaps[snaps.pfr_player_id == pfr].sort_values("week") if isinstance(pfr, str) else snaps.iloc[0:0]
        def snap_pct(sr):
            return round(100 * max(sr.offense_pct, sr.defense_pct), 0) if max(sr.offense_pct, sr.defense_pct) > 0 else round(100 * sr.st_pct, 0)
        last3 = [f"wk{int(s.week)} {int(snap_pct(s))}%" for _, s in pfr_s.tail(3).iterrows()]
        last = ps.iloc[-1] if len(ps) else None
        ks = [(int(x.week), key_stat(pos, x)) for _, x in ps.iterrows()]
        best = max(ks, key=lambda x: x[1]) if ks else None
        worst = min(ks, key=lambda x: x[1]) if ks else None
        bestl = f"wk{best[0]} " + line_for(pos, ps[ps.week == best[0]].iloc[0]) if best else None
        worstl = f"wk{worst[0]} " + line_for(pos, ps[ps.week == worst[0]].iloc[0]) if worst else None
        ir = inj.loc[gid] if gid in inj.index else None
        dpt = dep.get(gid)
        row = {
            "gsis_id": gid, "season": season, "week": week, "depth_chart_day": dep_day,
            "name": r.full_name, "team": r.team, "position": pos,
            "jersey": None if pd.isna(r.jersey_number) else int(r.jersey_number),
            "age": age, "height_in": r.height if not pd.isna(r.height) else p.get("height"),
            "weight_lb": r.weight if not pd.isna(r.weight) else p.get("weight"),
            "birthplace": b.get("birthplace") if len(b) else None,
            "high_school": b.get("high_school") if len(b) else None, "hs_state": hs_state, "hs_region": hs_region,
            **{k: (b.get(k) if len(b) and not pd.isna(b.get(k)) else None) for k in
               ["hs_count", "hs_same_state_as_birth", "colleges", "juco", "nickname", "throws", "career_av", "av_rank", "honors", "last_transaction"]},
            "hs_to_college": hs_to_college(hs_state, r.college if not pd.isna(r.college) else p.get("college_name")),
            "college": r.college if not pd.isna(r.college) else p.get("college_name"),
            "college_conf": p.get("college_conference") if len(p) else None,
            "draft": draft, "draft_age": draft_age,
            **{k: (cmb.get(k) if len(cmb) and not pd.isna(cmb.get(k)) else None) for k in ["forty", "vertical", "broad_jump", "bench", "cone", "shuttle"]},
            "years_exp": r.years_exp, "rookie_season": r.rookie_year if not pd.isna(r.rookie_year) else p.get("rookie_season"),
            **contract_row(d, gid, season),
            "roster_status": f"{r.status}" + (f" ({r.status_description_abbr})" if isinstance(r.status_description_abbr, str) else ""),
            "injury_status": (ir.report_status if ir is not None and isinstance(ir.report_status, str) else ("listed, no game status" if ir is not None else "not listed")),
            "injury": (ir.report_primary_injury if ir is not None and isinstance(ir.report_primary_injury, str) else None),
            "practice_status": (ir.practice_status if ir is not None and isinstance(ir.practice_status, str) else None),
            "depth_slot": dpt[0] if dpt else "not on depth chart", "depth_rank": dpt[1] if dpt else None,
            "last_snap_pct": snap_pct(pfr_s.iloc[-1]) if len(pfr_s) else None,
            "snap_pcts_last3": ", ".join(last3) or None,
            "last_targets": int(last.targets) if last is not None and not pd.isna(last.targets) else None,
            "last_carries": int(last.carries) if last is not None and not pd.isna(last.carries) else None,
            "last_target_share": round(100 * last.target_share, 0) if last is not None and not pd.isna(last.target_share) else None,
            "games_played": len(ps),
            "last_line": f"wk{int(last.week)} vs {last.opponent_team}: " + line_for(pos, last) if last is not None else None,
            "season_best": bestl, "season_worst": worstl,
        }
        row.update(team_ctx.get(r.team, {}))
        rows.append(row)
    snap = pd.DataFrame(rows)
    for f in FIELDS:
        if f not in snap:
            snap[f] = None
    if save:
        os.makedirs(os.path.join(PROF, str(season)), exist_ok=True)
        snap.to_parquet(os.path.join(PROF, str(season), f"wk{week:02d}_snapshot.parquet"), index=False)
        snap.to_csv(os.path.join(PROF, str(season), f"wk{week:02d}_snapshot.csv"), index=False)
    return snap


def load_snap(season, week):
    p = os.path.join(PROF, str(season), f"wk{week:02d}_snapshot.parquet")
    return pd.read_parquet(p) if os.path.exists(p) else None


# ---------------------------------------------------------------- changes

# fields that move every week by nature; still recorded, but kept out of the headline list
ROUTINE = {"age", "games_played", "last_line", "last_snap_pct", "snap_pcts_last3", "last_targets", "last_carries",
           "last_target_share", "season_best", "season_worst", "team_record", "opponent", "home_away", "kickoff",
           "roof", "surface", "stadium", "rest_days", "div_game", "spread_for_team", "total_line", "head_coach"}


def norm(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def changes(season, week, save=True):
    a, b = load_snap(season, week - 1), load_snap(season, week)
    if a is None or b is None:
        raise SystemExit(f"need snapshots for weeks {week-1} and {week}")
    a = a.set_index("gsis_id"); b = b.set_index("gsis_id")
    out = []
    for gid in b.index.union(a.index):
        if gid not in a.index:
            r = b.loc[gid]
            out.append((gid, r["name"], r.team, r.position, "roster", "on roster", None, "added"))
            continue
        if gid not in b.index:
            r = a.loc[gid]
            out.append((gid, r["name"], r.team, r.position, "roster", "on roster", "was on roster", "gone"))
            continue
        ra, rb = a.loc[gid], b.loc[gid]
        for f in FIELDS:
            va, vb = norm(ra.get(f)), norm(rb.get(f))
            if va != vb and not (va is None and vb is None):
                if f == "snap_pcts_last3" or (f == "team_qb_last" and va is None):
                    continue
                out.append((gid, rb["name"], rb.team, rb.position, BRACKET_OF[f], f, va, vb))
    ch = pd.DataFrame(out, columns=["gsis_id", "name", "team", "position", "bracket", "field", "before", "after"])
    ch["routine"] = ch.field.isin(ROUTINE)
    ch["kind"] = ch.apply(change_kind, axis=1)
    if save:
        os.makedirs(os.path.join(PROF, str(season)), exist_ok=True)
        ch.to_csv(os.path.join(PROF, str(season), f"wk{week:02d}_changes.csv"), index=False)
    return ch


def change_kind(r):
    """Short tag for a change, used to group players in the grade."""
    f, a, b = r.field, r.before, r.after
    if f == "depth_rank":
        try:
            return "depth: moved up" if float(b) < float(a) else "depth: moved down"
        except (TypeError, ValueError):
            return "depth: rank set" if a is None else "depth: off chart"
    if f == "depth_slot":
        return "depth: new slot" if b != "not on depth chart" else "depth: off chart"
    if f == "injury_status":
        if b == "not listed":
            return "health: off report"
        return f"health: {b}"
    if f == "practice_status":
        return f"practice: {b}" if b else "practice: off report"
    if f == "team":
        return "identity: new team"
    if f == "team_qb_last":
        return "team: new QB last game"
    if f == "roster_status":
        return f"roster: {b}"
    if f == "field" or f == "on roster":
        return f"roster: {b}"
    if f == "weight_lb":
        return "body: weight changed"
    if f.startswith("contract") or f == "cap_pct":
        return "contract: changed"
    if f == "head_coach":
        return "team: coach changed"
    return f"{r.bracket}: {f}"


# ---------------------------------------------------------------- grade

def grade(d, season, week, save=True):
    snap = load_snap(season, week)
    if snap is None:
        raise SystemExit("run snapshot first")
    ch = changes(season, week, save=save) if load_snap(season, week - 1) is not None else pd.DataFrame(columns=["gsis_id", "kind", "routine", "field", "before", "after", "bracket"])
    st = d.stats[d.stats.season == season]
    played = st[st.week == week]
    if played.empty:
        raise SystemExit(f"no box scores for week {week} yet")
    rows = []
    for _, r in played.iterrows():
        gid = r.player_id
        pos = r.position if isinstance(r.position, str) else "?"
        own = st[(st.player_id == gid) & (st.week <= week)]
        ks = own.apply(lambda x: key_stat(pos, x), axis=1)
        this = key_stat(pos, r)
        rank = int((ks > this).sum()) + 1
        n = len(own)
        prev = st[(st.player_id == gid) & (st.week < week)]
        prev_ks = prev.apply(lambda x: key_stat(pos, x), axis=1) if len(prev) else pd.Series(dtype=float)
        above = int((prev_ks < this).sum()) if len(prev_ks) else None
        if len(prev_ks) == 0:
            verdict = "first game"
        else:
            share = above / len(prev_ks)
            verdict = "top of his range" if this >= prev_ks.max() else (
                "bottom of his range" if this <= prev_ks.min() else ("upper half of his games" if share >= 0.5 else "lower half of his games"))
        pc = ch[(ch.gsis_id == gid) & (~ch.routine)]
        s = snap[snap.gsis_id == gid]
        s = s.iloc[0] if len(s) else {}
        rows.append({
            "gsis_id": gid, "name": r.player_display_name, "team": r.team, "opp": r.opponent_team, "position": pos,
            "line": line_for(pos, r), "key": round(this, 1), "rank_in_own_games": f"{ordinal(rank)} of {n}",
            "beat_prior_games": f"{above} of {len(prev_ks)}" if above is not None else "-", "verdict": verdict,
            "changes": "; ".join(f"{x.field}: {x.before} -> {x.after}" for _, x in pc.iterrows()),
            "change_kinds": "|".join(sorted(set(pc.kind))),
            **{f: s.get(f) for f in ["depth_slot", "depth_rank", "injury_status", "practice_status", "age", "years_exp",
                                     "hs_state", "hs_region", "high_school", "college", "draft", "contract_year",
                                     "home_away", "roof", "spread_for_team", "team_qb_last"]},
        })
    g = pd.DataFrame(rows)
    if save:
        os.makedirs(RES, exist_ok=True)
        g.to_csv(os.path.join(PROF, str(season), f"wk{week:02d}_grade.csv"), index=False)
        write_grade_md(season, week, g, ch)
    return g


def write_grade_md(season, week, g, ch):
    L = [f"# Week {week} {season}: every player's game against his profile and his changes", "",
         "Each game is placed among the player's own games this season (no averages). ",
         "Key number: QB pass+rush yds +20 per TD -25 per INT; RB/WR/TE scrimmage yds +20 per TD; "
         "defenders tackles + 4/sack + QB hits + 2/TFL + 5/INT + 2/PD + 4/FF; K points.", ""]
    # 1) changes that came into the week, and how each player came out
    L += ["## Changes coming into the week and how each player came out", ""]
    gk = g[g.change_kinds != ""].copy()
    kinds = {}
    for _, r in gk.iterrows():
        for k in r.change_kinds.split("|"):
            kinds.setdefault(k, []).append(r)
    for k in sorted(kinds, key=lambda k: -len(kinds[k])):
        rs = kinds[k]
        top = sum(1 for r in rs if r.verdict in ("top of his range", "upper half of his games"))
        L += [f"### {k} ({len(rs)} players: {top} upper half or better, {len(rs) - top} lower half or worse)", "",
              "| Player | Pos | Team | Line | Own games | Change |", "|---|---|---|---|---|---|"]
        for r in sorted(rs, key=lambda r: (r.position, r.team)):
            L.append(f"| {r['name']} | {r.position} | {r.team} vs {r.opp} | {r.line} | {r.rank_in_own_games} ({r.verdict}) | {r.changes} |")
        L.append("")
    # 2) players out / not playing who were on the roster with a change
    nop = ch[(~ch.routine) & (~ch.gsis_id.isin(g.gsis_id)) & ch.field.isin(["injury_status", "depth_rank", "depth_slot", "roster_status"])]
    if len(nop):
        L += ["## Players with a change who did not record a stat this week", "",
              "| Player | Pos | Team | Change |", "|---|---|---|---|"]
        for gid, grp in nop.groupby("gsis_id"):
            r = grp.iloc[0]
            L.append(f"| {r['name']} | {r.position} | {r.team} | " + "; ".join(f"{x.field}: {x.before} -> {x.after}" for _, x in grp.iterrows()) + " |")
        L.append("")
    # 3) every skill player, team by team
    L += ["## Every quarterback, back, receiver and tight end, team by team", ""]
    sk = g[g.position.isin(["QB", "RB", "FB", "WR", "TE"])]
    for t, grp in sk.groupby("team"):
        L += [f"### {t} vs {grp.opp.iloc[0]}", "", "| Player | Pos | Line | Own games | Depth | Injury | Changes |", "|---|---|---|---|---|---|---|"]
        for _, r in grp.sort_values(["position", "key"], ascending=[True, False]).iterrows():
            L.append(f"| {r['name']} | {r.position} | {r.line} | {r.rank_in_own_games} ({r.verdict}) | {r.depth_slot} {'' if pd.isna(r.depth_rank) else int(r.depth_rank)} | {r.injury_status} | {r.changes or '-'} |")
        L.append("")
    L += ["Defenders, kickers and punters are in data/profiles/%d/wk%02d_grade.csv." % (season, week), ""]
    with open(os.path.join(RES, f"GRADE_{season}_wk{week:02d}.md"), "w") as f:
        f.write("\n".join(L))


def write_changes_md(season, week, ch):
    L = [f"# Week {week} {season}: what changed since week {week - 1}", "",
         "Headline changes only (roster, health, depth, team, contract, body, background). "
         "Week-to-week usage and game context changes are in data/profiles/%d/wk%02d_changes.csv." % (season, week), ""]
    h = ch[~ch.routine]
    for k, grp in sorted(h.groupby("kind"), key=lambda x: -len(x[1])):
        L += [f"## {k} ({len(grp)})", "", "| Player | Pos | Team | Field | Before | After |", "|---|---|---|---|---|---|"]
        for _, r in grp.sort_values(["team", "position"]).iterrows():
            L.append(f"| {r['name']} | {r.position} | {r.team} | {r.field} | {r.before} | {r.after} |")
        L.append("")
    os.makedirs(RES, exist_ok=True)
    with open(os.path.join(RES, f"CHANGES_{season}_wk{week:02d}.md"), "w") as f:
        f.write("\n".join(L))


def check(d):
    """Mid-week check: profile everyone for the coming week as of today and mark what moved
    since the last check (or since last week's snapshot)."""
    season = d.season
    today = pd.Timestamp.today().strftime("%Y-%m-%d")
    up = d.games[d.games.result.isna()]
    if up.empty:
        raise SystemExit("no games left")
    week = int(up.week.min())
    tomorrow = (pd.Timestamp(today) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    snap = snapshot(d, week, save=False, asof=tomorrow)
    folder = os.path.join(PROF, str(season), "checks")
    os.makedirs(folder, exist_ok=True)
    prev_files = sorted(f for f in os.listdir(folder) if f.startswith(f"wk{week:02d}_") and f.endswith(".parquet") and today not in f)
    prev = pd.read_parquet(os.path.join(folder, prev_files[-1])) if prev_files else load_snap(season, week - 1)
    snap.to_parquet(os.path.join(folder, f"wk{week:02d}_{today}.parquet"), index=False)
    # write it as this week's snapshot too, so changes() and grade() pick it up
    os.makedirs(os.path.join(PROF, str(season)), exist_ok=True)
    snap.to_parquet(os.path.join(PROF, str(season), f"wk{week:02d}_snapshot.parquet"), index=False)
    if prev is None:
        print("first check, nothing to compare"); return
    tmp = os.path.join(PROF, str(season), "_prev.parquet")
    prev.to_parquet(tmp, index=False)
    a = prev.set_index("gsis_id"); b = snap.set_index("gsis_id")
    rows = []
    for gid in b.index.intersection(a.index):
        for f in FIELDS:
            if f in ROUTINE:
                continue
            va, vb = norm(a.loc[gid].get(f)), norm(b.loc[gid].get(f))
            if va != vb and f != "snap_pcts_last3":
                rb = b.loc[gid]
                rows.append({"name": rb["name"], "team": rb.team, "position": rb.position, "bracket": BRACKET_OF[f],
                             "field": f, "before": va, "after": vb})
    for gid in b.index.difference(a.index):
        rb = b.loc[gid]; rows.append({"name": rb["name"], "team": rb.team, "position": rb.position, "bracket": "roster", "field": "on roster", "before": None, "after": "added"})
    for gid in a.index.difference(b.index):
        ra = a.loc[gid]; rows.append({"name": ra["name"], "team": ra.team, "position": ra.position, "bracket": "roster", "field": "on roster", "before": "on roster", "after": "gone"})
    os.remove(tmp)
    ch = pd.DataFrame(rows)
    since = prev_files[-1][5:15] if prev_files else f"week {week - 1} snapshot"
    L = [f"# Mid-week check {today} (week {week}): what moved since {since}", ""]
    if ch.empty:
        L.append("No changes.")
    else:
        ch["kind"] = ch.apply(change_kind, axis=1)
        ch.to_csv(os.path.join(folder, f"wk{week:02d}_{today}_changes.csv"), index=False)
        skill = ch.position.isin(["QB", "RB", "WR", "TE"])
        for title, part in [("Quarterbacks, backs, receivers, tight ends", ch[skill]), ("Everyone else", ch[~skill])]:
            L += [f"## {title} ({len(part)} changes)", ""]
            for k, grp in sorted(part.groupby("kind"), key=lambda x: -len(x[1])):
                L += [f"### {k} ({len(grp)})", "", "| Player | Pos | Team | Field | Before | After |", "|---|---|---|---|---|---|"]
                L += [f"| {r['name']} | {r.position} | {r.team} | {r.field} | {r.before} | {r.after} |" for _, r in grp.sort_values(["team", "position"]).iterrows()]
                L.append("")
    os.makedirs(RES, exist_ok=True)
    open(os.path.join(RES, f"CHECK_{today}.md"), "w").write("\n".join(L))
    print(f"check {today} week {week}: {len(ch)} changes")


def season_summary(season):
    """Every change type across all graded weeks, for QB/RB/WR/TE, with each player-week listed."""
    rows = []
    for w in range(1, 23):
        f = os.path.join(PROF, str(season), f"wk{w:02d}_grade.csv")
        if os.path.exists(f):
            g = pd.read_csv(f); g["week"] = w; rows.append(g)
    g = pd.concat(rows)
    g = g[g.position.isin(["QB", "RB", "WR", "TE"]) & g.change_kinds.notna() & (g.verdict != "first game")]
    up = g.verdict.isin(["top of his range", "upper half of his games"])
    L = [f"# {season} season so far: QB, RB, WR, TE games after each kind of change", "",
         f"All player-games with a prior game: {int(up.sum())} of {len(g)} in the player's upper half. Each row below is one player in one week.", ""]
    kinds = {}
    for _, r in g.iterrows():
        for k in str(r.change_kinds).split("|"):
            kinds.setdefault(k, []).append(r)
    summary = sorted(((k, len(v), sum(1 for r in v if r.verdict in ("top of his range", "upper half of his games"))) for k, v in kinds.items()), key=lambda x: -x[1])
    L += ["| Change coming into the week | Player-games | Upper half or better |", "|---|---|---|"]
    L += [f"| {k} | {n} | {u} |" for k, n, u in summary]
    L.append("")
    for k, n, u in summary:
        if k.startswith(("team: new QB", "health", "practice", "depth", "identity: new team", "roster: ACT", "roster: INA")):
            L += [f"## {k} ({u} of {n} upper half)", "", "| Wk | Player | Pos | Team | Line | Own games | Change |", "|---|---|---|---|---|---|---|"]
            for r in sorted(kinds[k], key=lambda r: (r.week, r.team)):
                L.append(f"| {r.week} | {r['name']} | {r.position} | {r.team} vs {r.opp} | {r.line} | {r.rank_in_own_games} | {r.changes} |")
            L.append("")
    open(os.path.join(RES, f"SEASON_{season}_changes_vs_games.md"), "w").write("\n".join(L))


def player_card(season, name):
    snaps = []
    for w in range(1, 23):
        s = load_snap(season, w)
        if s is not None:
            m = s[s["name"].str.lower() == name.lower()]
            if len(m):
                snaps.append(m.iloc[0])
    if not snaps:
        raise SystemExit("not found")
    last = snaps[-1]
    print(f"# {last['name']} ({last.position}, {last.team})\n")
    for b, fs in BRACKETS.items():
        print(f"## {b}")
        for f in fs:
            vals = [(int(s.week), norm(s.get(f))) for s in snaps]
            hist, prev = [], object()
            for w, v in vals:
                if v != prev:
                    hist.append(f"wk{w}: {v}")
                prev = v
            print(f"- {f}: " + (" -> ".join(hist) if len(hist) > 1 else f"{norm(last.get(f))}"))
        print()


# ---------------------------------------------------------------- main

if __name__ == "__main__":
    cmd, season = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2026
    if cmd == "fetch":
        fetch(season); sys.exit()
    if cmd == "player":
        player_card(season, " ".join(sys.argv[3:])); sys.exit()
    d = Data(season)
    if cmd == "snapshot":
        snapshot(d, int(sys.argv[3]))
    elif cmd == "changes":
        w = int(sys.argv[3]); write_changes_md(season, w, changes(season, w))
    elif cmd == "season":
        season_summary(season)
    elif cmd == "check":
        check(d)
    elif cmd == "grade":
        grade(d, season, int(sys.argv[3]))
    elif cmd == "all":
        first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
        last = int(sys.argv[4]) if len(sys.argv) > 4 else int(d.stats.week.max()) + 1
        for w in range(first, last + 1):
            snapshot(d, w); print("snapshot", w, flush=True)
            if w > 1 and load_snap(season, w - 1) is not None:
                write_changes_md(season, w, changes(season, w))
            if w <= d.stats.week.max():
                grade(d, season, w); print("graded", w, flush=True)
