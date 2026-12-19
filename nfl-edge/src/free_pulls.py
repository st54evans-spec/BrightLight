"""Free live pulls that used to go through Firecrawl. Meant to run in the GitHub job
(.github/workflows/nfl-data.yml), where these sites are reachable directly.

  python3 src/free_pulls.py espn              scoreboard (this week), injuries, every team's roster
  python3 src/free_pulls.py weather           kickoff forecast for every unplayed outdoor game on the scoreboard
  python3 src/free_pulls.py hs SEASON [MAX]   high school, birthplace, college from Wikipedia infoboxes
                                              for players still missing (background.py queue order)

Output goes to data/live/ (json as pulled plus flat csv) and data/profiles/background.csv.
FanDuel lines are not here: FanDuel blocks plain requests, so lines stay a Firecrawl pull.
"""
import json, os, re, subprocess, sys, time, urllib.parse, urllib.request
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


# ---------------------------------------------------------------- high school (Wikipedia)
# Pro Football Reference refuses GitHub runners (403), so the job reads each player's Wikipedia
# infobox instead: high school, birthplace, college. A page counts only if its birth date or
# college matches nflverse's players.csv.
WIKI = "https://en.wikipedia.org/w/api.php"
WUA = {"User-Agent": "nfl-edge-research/1.0 (GitHub Actions data job)"}
STATES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
          "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
          "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
          "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
          "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
          "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
          "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
          "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
          "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
          "Wisconsin": "WI", "Wyoming": "WY", "District of Columbia": "DC", "Washington, D.C.": "DC"}


def wget(params):
    q = urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{WIKI}?{q}", headers=WUA), timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(5 * (i + 1))
    return {}


def clean(v):
    v = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<!--.*?-->", "", v or "", flags=re.S)
    v = re.sub(r"\{\{(?:flagicon|small|nowrap)\|?([^{}]*)\}\}", r"\1", v)
    v = re.sub(r"\{\{[^{}]*\}\}", "", v)
    v = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", v)
    v = re.sub(r"<br ?/?>", "; ", v)
    v = re.sub(r"'{2,}|<[^>]+>", "", v)
    return re.sub(r"\s+", " ", v).strip(" ;,")


def field(text, name):
    m = re.search(r"\n\s*\|\s*" + name + r"\s*=(.*?)(?=\n\s*\||\n\}\})", text, re.S)
    return m.group(1).strip() if m else ""


def state_of(text):
    hits = [(text.rfind(n), a) for n, a in STATES.items() if n in text]
    hits += [(m.start(), m.group(1)) for m in re.finditer(r"\b([A-Z]{2})\b", text) if m.group(1) in STATES.values()]
    return max(hits)[1] if hits else None


def wiki_player(name, birth, college, pos):
    side = "quarterback" if pos == "QB" else "American football"
    found = wget({"action": "query", "list": "search", "srsearch": f'"{name}" {side} NFL', "srlimit": 4})
    for hit in found.get("query", {}).get("search", []):
        pg = wget({"action": "parse", "page": hit["title"], "prop": "wikitext", "section": 0, "redirects": 1})
        t = pg.get("parse", {}).get("wikitext", "")
        if not re.search(r"\{\{\s*Infobox (NFL|gridiron|American football)", t, re.I):
            continue
        bd = re.search(r"(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})", field(t, "birth_date"))
        b_ok = bool(bd and birth and f"{int(bd.group(1)):04d}-{int(bd.group(2)):02d}-{int(bd.group(3)):02d}" == birth[:10])
        col = clean(field(t, "college"))
        c_ok = bool(college and college != "nan" and col and college.split()[0].lower() in col.lower())
        if not (b_ok or c_ok):
            continue
        hs_raw = clean(field(t, "high_school"))
        bp = clean(field(t, "birth_place"))
        return {"high_school": hs_raw or None, "hs_state": state_of(hs_raw) if hs_raw else None,
                "hs_count": len([x for x in hs_raw.split(";") if x.strip()]) or None,
                "birthplace": bp or None, "birth_state": state_of(bp) if bp else None,
                "birth_country": "USA" if bp and state_of(bp) else None,
                "colleges": col or None, "wiki_title": hit["title"], "wiki_match": "birth date" if b_ok else "college"}
    return None


def hs(season, limit=600):
    q = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "src", "background.py"), "queue", str(season)],
                       capture_output=True, text=True, check=True).stdout.split()[:limit]
    pl = pd.read_csv(os.path.join(ROOT, "data", "raw", "prof", "players.csv"), low_memory=False)
    pl = pl[pl.pfr_id.isin(q)].drop_duplicates("pfr_id").set_index("pfr_id")
    print("high school queue:", len(q), "this run")
    rows, miss = [], 0
    for pid in q:
        if pid not in pl.index:
            continue
        p = pl.loc[pid]
        r = wiki_player(str(p.display_name), str(p.get("birth_date") or ""), str(p.get("college_name") or ""), p.position)
        if r is None:
            miss += 1
            continue
        r.update({"pfr_id": pid, "gsis_id": p.gsis_id})
        rows.append(r)
        time.sleep(0.5)
    print(f"wikipedia: {len(rows)} matched, {miss} not found")
    if not rows:
        return
    new = pd.DataFrame(rows)
    new["hs_same_state_as_birth"] = (new.hs_state == new.birth_state).map({True: "yes", False: "no"})
    new["source"] = "wikipedia"
    out = os.path.join(ROOT, "data", "profiles", "background.csv")
    if os.path.exists(out):
        old = pd.read_csv(out)
        new = pd.concat([old[~old.pfr_id.isin(new.pfr_id)], new], ignore_index=True)
    new.to_csv(out, index=False)
    print(f"background.csv now {len(new)} players; with high school {new.high_school.notna().sum()}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "espn":
        espn()
    elif cmd == "weather":
        weather()
    elif cmd == "hs":
        hs(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 600)
