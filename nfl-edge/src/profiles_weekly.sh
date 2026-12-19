#!/bin/bash
# Weekly player profile tracker. Run during the week (Tue, Thu, Sat) and again after the games.
#   bash src/profiles_weekly.sh check          refresh sources, profile everyone as of today, mark changes
#   bash src/profiles_weekly.sh grade WEEK     after the games: grade WEEK against profiles and changes
cd "$(dirname "$0")/.." || exit 1
SEASON=${SEASON:-2026}
python3 src/profiles.py fetch $SEASON || exit 1
case "$1" in
  check) python3 src/profiles.py check $SEASON ;;
  grade) python3 src/profiles.py grade $SEASON "$2" && python3 src/profiles.py changes $SEASON "$2" ;;
esac
# New players with no background yet: list their PFR ids for the next Firecrawl batch
python3 -I src/background.py queue $SEASON > /tmp/background_queue.txt
