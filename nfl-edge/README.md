# NFL edge research

Research code for the NFL player grading and game projection project.
Plan: see the "NFL Player Grading Plan" doc in the project.

## Run (in order)

```
pip install -r requirements.txt
python src/fetch_data.py        # games file + team passing by game
python src/fetch_all.py         # every free player data set, 1999 to now
python src/player_games.py      # one row per player per game, all sources joined
python src/grades.py            # position grading points, per game and going into each game
python src/matchups.py          # player-vs-player matchup cells for every game
python src/twins.py 2026_13_SF_NYG   # twins for one game (or --all-upcoming)
python src/backtest_twins.py 2018    # walk-forward test of twins vs the line
python src/dst_travel_test.py   # daylight saving travel test
python src/history.py           # 1970-now classic grades (QB/RB/WR/TE + defense allowed)
python src/classic_twins.py 2026_13_SF_NYG   # twins from every game since 1970
python src/learn_weights.py     # which grading points matter against the line (train 2018-22, test 2023-26)
python src/predict_upcoming.py  # leans for unplayed games
python src/madden.py            # Madden 02-27 ratings, every player, every attribute, by season
python src/madden_test.py       # Madden ratings in every matchup cell + test against the line (results/MADDEN.md)
python src/madden_teams.py      # team Madden numbers per edition, every past game run on them, twins for unplayed games
python src/this_week.py 2026 11 2026-11-21   # every game this week with its closest past games, one by one (results/THIS_WEEK.md)
```

## How it fits together

| Step | Output | What's in it |
| --- | --- | --- |
| Player-game store | `data/processed/player_games.parquet` | 579,667 player-games, 12,129 players, 7,423 games (1999 to now). Box score, snaps (2012+), pressures, coverage, drops, broken tackles (2018+), charting (2022+), situational splits from play by play, penalties, age, experience, injury status |
| Grades | `data/processed/player_grades.parquet` | For every player-game: `g_` what they did that game, `pre_` their 0-100 grade going in (earlier games only, recent weighted more), for every grading point of their position plus situational splits (cold, wind, dome, primetime, road, turf, late season, after clock change, short week) |
| Matchup cells | `data/processed/game_cells.parquet` | One row per offense per game: QB, RB, WR1-3, TE, OT1-2, IOL1-3 vs EDGE1-2, DL1-2, LB1-2, CB1-3, S1-2, each player's own grades, plus travel, body clock, rest, weather, roof, coaches, referee, line, and what happened |
| Twins | `results/twins/<game>.md` | For a game: each player pairing, the 15 closest past pass matchups, the 15 closest run matchups, and the 20 closest whole games, each listed on its own |

Grading points by position are defined in `src/grades.py` (`traits`). Data limits: linemen
have individual snap and penalty data only from 2012; coverage, pressure and broken-tackle
data start in 2018; charting (blitz, play action, drops, contested catches) in 2022.
Game results, scores, weather and lines go back to 1966 in `data/raw/history`.
Before 1999, per-game QB, RB, WR and TE logs back to 1970 come from Pro Football Reference
scrapes published at github.com/jawkneemai/PFRWebScrape (copy them into
`data/raw/history/pfr_logs`). No free source we can reach has defensive or line players
before 1999, so older defenses are graded by what opposing offenses did against them.

Data comes from [nflverse](https://github.com/nflverse): game results, schedule,
stadium, weather and closing lines (`games.csv`), and play-by-play reduced to
per-team passing numbers per game. Raw data is not committed; the scripts rebuild it.

## Tests so far

- [Daylight saving travel test](results/DST_TRAVEL.md)
- Trip ledger: `python src/trip_ledger.py` writes every road game as its own row
  (route, time zones, body-clock kickoff, clock change, rest, trip before, weather,
  QBs, passing profiles, line, result) to `results/trip_ledger.csv`.
- Game matches: `python src/find_matches.py SF NYG 2026-12-06` lists every past trip
  that matches an upcoming game, layer by layer, one game per row. Examples in
  [results/matches](results/matches).

## Weekly player profile tracker

Every rostered player (about 2,400 a week, practice squad and IR included) gets a profile row
each week, sorted into 13 brackets: identity, body, background (high school, birthplace,
college path, JUCO, nickname, throwing hand), honors (career AV, Pro Bowls, All-Pro, awards,
last transaction), career, contract (APY, guarantees, contract year, cap share), roster status,
health (injury report and practice), depth chart slot and rank, usage (snap share, targets,
carries), production (last line, season best and worst), team (last QB, coach, record) and game
(opponent, home/away, kickoff, roof, surface, rest, spread, total).

- `python3 src/profiles.py all 2026` builds every week, marks changes week to week
  (`results/profiles/CHANGES_*.md`) and grades each played week (`results/profiles/GRADE_*.md`).
  Each game is placed among the player's own games ("3rd of 13"), never against an average,
  and every change that came into the week is listed with how that player came out.
- `python3 src/profiles.py check 2026` during the week: profiles everyone as of today and
  marks what moved since the last check (`results/profiles/CHECK_<date>.md`).
- `python3 src/profiles.py player 2026 Travis Kelce` prints one player's card with every
  field's history through the season.
- High school and the rest of the background bracket come from each player's Pro Football
  Reference page through a Firecrawl batch job: `src/background.py queue` lists who is
  missing, `src/background.py parse EXPORT.jsonl` adds an export to
  `data/profiles/background.csv`.
- `python3 -I src/background_study.py 2020 2026` checks background traits against games
  (homecoming games, cold games by home climate, JUCO path, stayed home vs left home):
  [results/profiles/BACKGROUND_STUDY.md](results/profiles/BACKGROUND_STUDY.md).
