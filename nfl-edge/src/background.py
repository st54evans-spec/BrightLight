"""Background bracket for every player: high school, hometown, college path, honors, transactions.

Source: each player's Pro Football Reference page, fetched as markdown through a
Firecrawl batch job and exported as jsonl (one page per line, `url` + `content`).

  python3 -I src/background.py queue SEASON          list players still missing (pfr ids, priority order)
  python3 -I src/background.py parse EXPORT.jsonl    add pages from an export to data/profiles/background.csv

Fields written: gsis_id, pfr_id, high_school, hs_state, hs_count, birthplace, birth_state,
birth_country, hs_same_state_as_birth, colleges, college_count, juco, nickname, throws,
career_av, av_rank, honors, transactions, last_transaction, hs_state_vs_college.
"""
import json, os, re, sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "profiles", "background.csv")
RAW = os.path.join(ROOT, "data", "raw", "prof")

LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
JUCO_HINTS = ("Community", "CC", "Junior", "J.C.", "JC", "Reedley", "Hutchinson", "Iowa Western", "Butler",
              "Garden City", "East Mississippi", "Copiah", "Coffeyville", "Blinn", "Pearl River", "Northwest Mississippi",
              "Independence", "Fort Scott", "Dodge City", "Navarro", "Trinity Valley", "Mississippi Gulf Coast",
              "Highland", "Arizona Western", "Riverside", "College of the Canyons", "Saddleback", "Grossmont",
              "Fresno City", "Diablo Valley", "Laney", "San Mateo", "Butte", "El Camino", "Pasadena City",
              "Hinds", "Itawamba", "Jones County", "Holmes", "Coahoma", "Iowa Central", "Ellsworth", "Lackawanna",
              "ASA", "Monroe", "Nassau", "Erie", "Snow", "Dixie", "Scottsdale", "Glendale", "Mesa", "Phoenix",
              "Kilgore", "Tyler", "Cisco", "Georgia Military", "Hutchinson", "Coffeyville", "Cerritos", "Long Beach City",
              "Ventura", "Golden West", "Mt. San Antonio", "Chaffey", "Citrus", "Victor Valley", "Contra Costa", "Sierra")


def section(c, start, stop_pat=r"\n\*\*[A-Z]"):
    i = c.find(start)
    if i < 0:
        return ""
    rest = c[i + len(start):]
    m = re.search(stop_pat, rest)
    return rest[:m.start()] if m else rest[:800]


def parse_page(url, c):
    pfr = url.rstrip("/").split("/")[-1].replace(".htm", "")
    c = c.replace("\xa0", " ")
    r = {"pfr_id": pfr, "birthplace": None, "birth_state": None, "birth_country": None}
    hs = section(c, "**High School**:")
    pairs = LINK.findall(hs)
    schools = [(n, None) for n, u in pairs if "high_schools.cgi?id=" in u]
    states = [n for n, u in pairs if "hs_state=" in u]
    names = [n for n, u in pairs if "high_schools.cgi?id=" in u]
    r["high_school"] = "; ".join(f"{n} ({s})" for n, s in zip(names, states)) if names else None
    r["hs_state"] = states[-1] if states else None   # last listed is usually where he finished
    r["hs_count"] = len(names) or None
    born = section(c, "**Born:**")
    m = re.search(r"\bin ([^\[\(\n]+?),\s*\[([A-Za-z ]+)\]\(([^)]+)\)", born)
    if m:
        r["birthplace"] = f"{m.group(1).strip()}, {m.group(2)}"
        r["birth_state"] = m.group(2) if "state=" in m.group(3) else None
        cm = re.search(r"country=([A-Z]+)", m.group(3))
        r["birth_country"] = cm.group(1) if cm else None
    else:
        m2 = re.search(r"\bin ([^\(\n]+)", born)
        r["birthplace"] = m2.group(1).strip() if m2 else None
    col = section(c, "**College**:")
    cols = [n for n, u in LINK.findall(col) if "/schools/" in u and "College Stats" not in n]
    r["colleges"] = " > ".join(cols) or None
    r["college_count"] = len(cols) or None
    r["juco"] = "yes" if len(cols) > 1 and any(any(h in x for h in JUCO_HINTS) for x in cols[:-1]) else ("no" if cols else None)
    nm = re.search(r"\n\*\*\(([^)]+)\)\*\*", c[:3000] if c.find("**Position**") < 0 else c[:c.find("**Position**")])
    r["nickname"] = nm.group(1) if nm else None
    th = re.search(r"\*\*Throws:\*\*\s*(\w+)", c)
    r["throws"] = th.group(1) if th else None
    av = re.search(r"Weighted Career AV[^\n]*?:\*\*\s*(\d+)\s*\((\d+)\w* overall", c)
    r["career_av"] = int(av.group(1)) if av else None
    r["av_rank"] = int(av.group(2)) if av else None
    hon = section(c, "More bio, uniform, draft info", r"\n\[\d+\]|\[Become a Stathead")
    honors = [LINK.sub(r"\1", x.strip("- ").strip()) for x in hon.split("\n") if x.strip().startswith("- ")]
    r["honors"] = "; ".join(honors) or None
    tr = section(c, "## Transactions", r"\n## ")
    items = re.findall(r"- \*\*([A-Za-z]+ \d+, \d{4}):\*\*\s*(.+)", tr)
    tx = [f"{d}: {LINK.sub(r'\1', t).strip()}" for d, t in items if "ctivated" not in t]
    r["transactions"] = " | ".join(tx[:12]) or None
    r["last_transaction"] = tx[0] if tx else None
    return r


def parse(path):
    pl = pd.read_csv(os.path.join(RAW, "players.csv"), low_memory=False, usecols=["gsis_id", "pfr_id", "college_name"])
    gs = dict(zip(pl.pfr_id, pl.gsis_id))
    rows = []
    for line in open(path):
        j = json.loads(line)
        if j.get("status") != "completed" or not j.get("content"):
            continue
        r = parse_page(j["url"], j["content"])
        r["gsis_id"] = gs.get(r["pfr_id"])
        rows.append(r)
    new = pd.DataFrame(rows)
    new = new[new.high_school.notna() | new.birthplace.notna() | new.colleges.notna()] if len(new) else new
    if new.empty:
        print("nothing parsed"); return
    new["hs_same_state_as_birth"] = (new.hs_state == new.birth_state).map({True: "yes", False: "no"})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if os.path.exists(OUT):
        old = pd.read_csv(OUT)
        new = pd.concat([old[~old.pfr_id.isin(new.pfr_id)], new], ignore_index=True)
    new.to_csv(OUT, index=False)
    print(f"parsed {len(rows)}; background.csv now {len(new)} players; with high school {new.high_school.notna().sum()}")


def queue(season):
    r = pd.read_csv(os.path.join(RAW, f"roster_weekly_{season}.csv"), low_memory=False)
    r = r[(r.week == r.week.max()) & r.status.isin(["ACT", "RES", "INA", "DEV"]) & r.gsis_id.notna()]
    p = pd.read_csv(os.path.join(RAW, "players.csv"), low_memory=False).set_index("gsis_id")
    r["pfr"] = p.reindex(r.gsis_id).pfr_id.values
    have = set(pd.read_csv(OUT).pfr_id) if os.path.exists(OUT) else set()
    s = pd.read_csv(os.path.join(RAW, f"stats_player_week_{season}.csv"), low_memory=False, usecols=["player_id"])
    r["pri"] = r.position.map({"QB": 0, "RB": 1, "WR": 1, "TE": 1, "FB": 2}).fillna(3) + (~r.gsis_id.isin(set(s.player_id))) * 4
    r = r[r.pfr.notna() & ~r.pfr.isin(have)].drop_duplicates("pfr").sort_values(["pri", "team"])
    print(" ".join(r.pfr))
    print(len(r), "missing", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1] == "parse":
        parse(sys.argv[2])
    elif sys.argv[1] == "queue":
        queue(int(sys.argv[2]))
