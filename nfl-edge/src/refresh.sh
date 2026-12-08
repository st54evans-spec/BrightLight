#!/bin/bash
cd /home/user/BrightLight/nfl-edge
set -x
date
python3 -c "import sys; sys.path.insert(0,'src'); import fetch_data; fetch_data.fetch_games()" || exit 1
python3 src/fetch_all.py 2>&1 | grep -v "^have" | tail -20
date; python3 src/player_games.py 2>&1 | tail -5 || exit 1
date; python3 src/grades.py 2>&1 | tail -5 || exit 1
date; python3 src/matchups.py 2>&1 | tail -5 || exit 1
date; python3 src/possession.py 2>&1 | tail -3
date; python3 src/team_context.py 2>&1 | tail -3
date; python3 src/trait_match.py build 2>&1 | tail -8
date; if [ -f data/processed/top_out_games.parquet ]; then python3 src/topout.py build current 2>&1 | tail -2; else python3 src/topout.py build 2>&1 | tail -3; fi
date; echo REFRESH_DONE
