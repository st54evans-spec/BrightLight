"""Does where a player grew up show up in his games?

For every QB, RB, WR and TE with a high school on file, every regular-season game
2020 to now is placed among that player's own games of the same season (his own
range, no league averages). Then the games are split by background situations:

  homecoming    the game is played in the state where he went to high school
  cold, warm-HS a game at 40F or colder, outdoors, for a player who grew up in a warm state
  cold, cold-HS the same cold games for players who grew up in a cold state
  JUCO path     players who went through junior college, all games
  stayed home   players who went to college in their high-school state vs those who left

Each situation lists every player and game, and counts how many of those games
landed in the upper half of that player's own season.

  python3 -I src/background_study.py [FIRST_SEASON] [LAST_SEASON]
"""
import os, sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from profiles import key_stat, line_for, WARM, hs_to_college

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "prof")
TEAM_STATE = {"ARI": "AZ", "ATL": "GA", "BAL": "MD", "BUF": "NY", "CAR": "NC", "CHI": "IL", "CIN": "OH", "CLE": "OH",
              "DAL": "TX", "DEN": "CO", "DET": "MI", "GB": "WI", "HOU": "TX", "IND": "IN", "JAX": "FL", "KC": "MO",
              "LV": "NV", "LAC": "CA", "LA": "CA", "MIA": "FL", "MIN": "MN", "NE": "MA", "NO": "LA", "NYG": "NJ",
              "NYJ": "NJ", "PHI": "PA", "PIT": "PA", "SF": "CA", "SEA": "WA", "TB": "FL", "TEN": "TN", "WAS": "MD"}


def main(first, last):
    bg = pd.read_csv(os.path.join(ROOT, "data", "profiles", "background.csv"))
    bg = bg[bg.gsis_id.notna()].drop_duplicates("gsis_id").set_index("gsis_id")
    pl = pd.read_csv(os.path.join(RAW, "players.csv"), low_memory=False).set_index("gsis_id")
    g = pd.read_csv(os.path.join(RAW, "games.csv"))
    g = g[g.game_type == "REG"].set_index("game_id")
    frames = []
    for s in range(first, last + 1):
        p = os.path.join(RAW, f"stats_player_week_{s}.csv")
        if os.path.exists(p):
            frames.append(pd.read_csv(p, low_memory=False))
    st = pd.concat(frames)
    st = st[(st.season_type == "REG") & st.position.isin(["QB", "RB", "WR", "TE"]) & st.player_id.isin(bg.index)]
    st = st[st.game_id.isin(g.index)].copy()
    st["key"] = st.apply(lambda r: key_stat(r.position, r), axis=1)
    # place each game in the player's own season: share of his other games it beat
    st["n"] = st.groupby(["player_id", "season"]).key.transform("size")
    st = st[st.n >= 4]
    st["beat"] = st.groupby(["player_id", "season"]).key.rank(method="average") - 1
    st["upper"] = st.beat / (st.n - 1) >= 0.5
    gg = g.reindex(st.game_id)
    st["game_state"] = [None if loc == "Neutral" else TEAM_STATE.get(h) for loc, h in zip(gg.location, gg.home_team)]
    st["temp"] = gg.temp.values
    st["outdoors"] = gg.roof.isin(["outdoors", "open"]).values
    st["hs_state"] = bg.reindex(st.player_id).hs_state.values
    st["juco"] = bg.reindex(st.player_id).juco.values
    st["college"] = pl.reindex(st.player_id).college_name.values
    st["path"] = [hs_to_college(h, c) for h, c in zip(st.hs_state, st.college)]
    st["line"] = st.apply(lambda r: line_for(r.position, r), axis=1)

    sits = {
        "Homecoming: game in his high-school state": st[st.game_state == st.hs_state],
        "Cold game (40F or colder, outdoors), grew up in a warm state": st[(st.temp <= 40) & st.outdoors & st.hs_state.isin(WARM)],
        "Cold game (40F or colder, outdoors), grew up in a cold state": st[(st.temp <= 40) & st.outdoors & st.hs_state.notna() & ~st.hs_state.isin(WARM)],
        "JUCO path, all games": st[st.juco == "yes"],
        "Stayed in home state for college, all games": st[st.path == "stayed in home state"],
        "Left home state for college, all games": st[st.path.fillna("").str.startswith("left")],
    }
    L = [f"# Background study: QB, RB, WR, TE games {first} to {last}", "",
         f"{st.player_id.nunique()} players with a high school on file, {len(st)} games. Each game is placed in that "
         "player's own season (upper half = beat at least half of his other games that year). "
         "Nothing is pooled across players except the count in each heading.",
         f"For reference, {int(st.upper.sum())} of {len(st)} of all these games ({100 * st.upper.mean():.1f}%) land in the upper half "
         "(ties count as upper), so a situation only means something if it sits well away from that.", ""]
    for name, d in sits.items():
        up = int(d.upper.sum())
        L += [f"## {name}: {up} of {len(d)} games in the player's upper half ({d.player_id.nunique()} players)", ""]
        if "all games" in name:
            per = d.groupby(["player_display_name", "position"]).agg(games=("upper", "size"), upper=("upper", "sum")).reset_index()
            per = per.sort_values("games", ascending=False).head(40)
            L += ["| Player | Pos | Games | Upper half |", "|---|---|---|---|"]
            L += [f"| {r.player_display_name} | {r.position} | {r.games} | {int(r.upper)} |" for _, r in per.iterrows()]
        else:
            L += ["| Player | Pos | HS state | Season wk | Game | Temp | Line | Own season |", "|---|---|---|---|---|---|---|---|"]
            for _, r in d.sort_values(["player_display_name", "season", "week"]).iterrows():
                L.append(f"| {r.player_display_name} | {r.position} | {r.hs_state} | {r.season} wk{r.week} | {r.game_id} | "
                         f"{'' if pd.isna(r.temp) else int(r.temp)} | {r.line} | {'upper' if r.upper else 'lower'} ({int(r.beat)} of {int(r.n) - 1}) |")
        L.append("")
    os.makedirs(os.path.join(ROOT, "results", "profiles"), exist_ok=True)
    out = os.path.join(ROOT, "results", "profiles", "BACKGROUND_STUDY.md")
    open(out, "w").write("\n".join(L))
    for name, d in sits.items():
        print(f"{name}: {int(d.upper.sum())}/{len(d)} upper half, {d.player_id.nunique()} players")


if __name__ == "__main__":
    a = int(sys.argv[1]) if len(sys.argv) > 1 else 2020
    b = int(sys.argv[2]) if len(sys.argv) > 2 else 2026
    main(a, b)
