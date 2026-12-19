"""Free live pulls that used to go through Firecrawl. Meant to run in the GitHub job
(.github/workflows/nfl-data.yml), where these sites are reachable directly.

  python3 src/free_pulls.py espn              scoreboard (this week), injuries, every team's roster
  python3 src/free_pulls.py weather           kickoff forecast for every unplayed outdoor game on the scoreboard
  python3 src/free_pulls.py hs SEASON [MAX]   high school / background pages from Pro Football Reference
                                              for players still missing (background.py queue order)

Output goes to data/live/ (json as pulled plus flat csv) and data/profiles/background.csv.
FanDuel lines are not here: FanDuel blocks plain requests, so lines stay a Firecrawl pull.
"""
import json, os, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, "data", "live")
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def get(url, as_json=True, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                b = r.read()
            return json.loads(b) if as_json else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 403):
                raise
            time.sleep(5 * (i + 1))
        except Exception:
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"failed {url}")


def save(name, obj):
    os.makedirs(LIVE, exist_ok=True)
    with open(os.path.join(LIVE, name), "w") as f:
        json.dump(obj, f, indent=1)


# ---------------------------------------------------------------- ESPN
def espn():
    sb = get(f"{ESPN}/scoreboard")
    save("espn_scoreboard.json", sb)
    rows = []
    for e in sb.get("events", []):
        c = e["competitions"][0]
        t = {x["homeAway"]: x for x in c["competitors"]}
        v = c.get("venue", {})
        w = e.get("weather") or {}
        odds = (c.get("odds") or [{}])[0]
        rows.append({
            "espn_id": e["id"], "kickoff_utc": e["date"], "status": c["status"]["type"]["name"],
            "away": t["away"]["team"]["abbreviation"], "home": t["home"]["team"]["abbreviation"],
            "away_score": t["away"].get("score"), "home_score": t["home"].get("score"),
            "venue": v.get("fullName"), "city": v.get("address", {}).get("city"),
            "state": v.get("address", {}).get("state"), "indoor": v.get("indoor"),
            "espn_weather": w.get("displayValue"), "espn_temp": w.get("temperature"),
            "spread": odds.get("details"), "total": odds.get("overUnder"),
            "broadcast": ", ".join(n for b in c.get("broadcasts", []) for n in b.get("names", [])),
        })
    pd.DataFrame(rows).to_csv(os.path.join(LIVE, "scoreboard.csv"), index=False)
    print("scoreboard", len(rows), "games, week", sb.get("week", {}).get("number"))

    inj = get(f"{ESPN}/injuries")
    save("espn_injuries.json", inj)
    rows = []
    for team in inj.get("injuries", []):
        for i in team.get("injuries", []):
            a = i.get("athlete", {})
            rows.append({"team": team.get("displayName"), "player": a.get("displayName"),
                         "pos": a.get("position", {}).get("abbreviation"), "status": i.get("status"),
                         "date": i.get("date"), "type": i.get("type", {}).get("description"),
                         "detail": (i.get("details") or {}).get("type"),
                         "return": (i.get("details") or {}).get("returnDate"),
                         "comment": i.get("shortComment")})
    pd.DataFrame(rows).to_csv(os.path.join(LIVE, "injuries.csv"), index=False)
    print("injuries", len(rows))

    teams = get(f"{ESPN}/teams")["sports"][0]["leagues"][0]["teams"]
    rows = []
    for t in teams:
        t = t["team"]
        r = get(f"{ESPN}/teams/{t['id']}/roster")
        for grp in r.get("athletes", []):
            for a in grp.get("items", []):
                rows.append({"team": t["abbreviation"], "group": grp.get("position"),
                             "player": a.get("displayName"), "espn_id": a.get("id"),
                             "pos": a.get("position", {}).get("abbreviation"), "jersey": a.get("jersey"),
                             "age": a.get("age"), "exp": a.get("experience", {}).get("years"),
                             "college": (a.get("college") or {}).get("name"),
                             "birth_city": a.get("birthPlace", {}).get("city"),
                             "birth_state": a.get("birthPlace", {}).get("state"),
                             "status": (a.get("status") or {}).get("name"),
                             "injury": "; ".join(x.get("status", "") for x in a.get("injuries", []))})
        time.sleep(0.3)
    pd.DataFrame(rows).to_csv(os.path.join(LIVE, "rosters.csv"), index=False)
    print("rosters", len(rows), "players")


# ---------------------------------------------------------------- weather (open-meteo, free, no key)
def weather():
    sb = pd.read_csv(os.path.join(LIVE, "scoreboard.csv"))
    out = []
    for _, g in sb.iterrows():
        row = {"espn_id": g.espn_id, "away": g.away, "home": g.home, "kickoff_utc": g.kickoff_utc,
               "venue": g.venue, "indoor": g.indoor}
        if g.indoor is True or str(g.indoor).lower() == "true" or g.status != "STATUS_SCHEDULED":
            out.append(row); continue
        try:
            q = urllib.parse.urlencode({"name": g.city, "count": 5, "country_code": "US"})
            hits = get(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results", [])
            if g.state:
                hits = [h for h in hits if g.state.lower() in (h.get("admin1", "").lower(), "")] or hits
            if not hits:
                out.append(row); continue
            lat, lon = hits[0]["latitude"], hits[0]["longitude"]
            k = datetime.fromisoformat(g.kickoff_utc.replace("Z", "+00:00")).astimezone(timezone.utc)
            q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "timezone": "UTC",
                                        "hourly": "temperature_2m,wind_speed_10m,wind_gusts_10m,precipitation_probability,precipitation,snowfall",
                                        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
                                        "precipitation_unit": "inch", "start_date": k.date().isoformat(),
                                        "end_date": (k + timedelta(days=1)).date().isoformat()})
            h = get(f"https://api.open-meteo.com/v1/forecast?{q}")["hourly"]
            times = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in h["time"]]
            idx = [i for i, t in enumerate(times) if 0 <= (t - k).total_seconds() < 4 * 3600] or [0]
            pick = lambda key, f: f(h[key][i] for i in idx if h[key][i] is not None) if any(h[key][i] is not None for i in idx) else None
            row.update({"lat": lat, "lon": lon,
                        "temp_f": pick("temperature_2m", lambda x: round(sum(x) / len(idx), 1)),
                        "wind_mph_max": pick("wind_speed_10m", max), "gust_mph_max": pick("wind_gusts_10m", max),
                        "rain_chance_max": pick("precipitation_probability", max),
                        "precip_in": pick("precipitation", sum), "snow_in": pick("snowfall", sum)})
        except Exception as e:
            row["error"] = str(e)[:120]
        out.append(row)
    pd.DataFrame(out).to_csv(os.path.join(LIVE, "weather.csv"), index=False)
    print("weather", len(out), "games")


# ---------------------------------------------------------------- high school (Pro Football Reference)
def hs(season, limit=600):
    from markdownify import markdownify
    sys.path.insert(0, os.path.join(ROOT, "src"))
    q = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "src", "background.py"), "queue", str(season)],
                       capture_output=True, text=True, check=True).stdout.split()
    q = q[:limit]
    print("high school queue:", len(q), "this run")
    tmp = os.path.join(LIVE, "pfr_pages.jsonl")
    os.makedirs(LIVE, exist_ok=True)
    done = blocked = 0
    with open(tmp, "w") as f:
        for pid in q:
            url = f"https://www.pro-football-reference.com/players/{pid[0]}/{pid}.htm"
            try:
                html = get(url, as_json=False, tries=2)
            except urllib.error.HTTPError as e:
                if e.code == 403 or e.code == 429:
                    blocked += 1
                    if blocked >= 3:
                        print("PFR is refusing this runner; stopping"); break
                continue
            except Exception:
                continue
            html = html.replace("<!--", "").replace("-->", "")   # PFR hides some tables in comments
            a, b = html.find('id="meta"'), html.find('id="all_transactions"')
            body = html[a - 200 if a > 0 else 0: (b + 20000) if b > 0 else len(html)]
            md = markdownify(body, heading_style="ATX").replace("https://www.pro-football-reference.com", "")
            f.write(json.dumps({"url": url, "status": "completed", "content": md}) + "\n")
            done += 1
            time.sleep(3.5)   # PFR allows about 20 requests a minute
    print("fetched", done)
    if done:
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "src", "background.py"), "parse", tmp], check=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "espn":
        espn()
    elif cmd == "weather":
        weather()
    elif cmd == "hs":
        hs(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 600)
