#!/usr/bin/env python3
"""Cambridge Mathematics of Information — DPMMS/DAMTP people grid."""
import json, sqlite3, re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Cambridge"
PROGRAM = "Mathematics of Information"
SOURCE  = "https://www.maths.cam.ac.uk/people"

# The /people page is a 4-col grid of td cells. Each td has
#   .views-field-field-portrait (image + link)
#   .views-field-title          (name + link)
# There are no role/title strings on the index page.
TITLE_PREFIX_RE = re.compile(
    r"^(Professor|Prof\.?|Dr\.?|Mr\.?|Mrs\.?|Ms\.?|Sir|Dame|Lord|Lady)\s+",
    re.IGNORECASE,
)

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape():
    html = fetch(SOURCE)
    soup = BeautifulSoup(html, "lxml")

    # Primary: title-field (name + link)
    title_cells = soup.select(".views-field-title")
    if len(title_cells) < 5:
        # counter-probe
        cls = Counter()
        for d in soup.find_all(True, class_=True):
            for c in d.get("class", []): cls[c] += 1
        print("  sparse title cells; top classes:", cls.most_common(15))
        # fallback: td within the table
        title_cells = soup.select("td .views-field-title") or soup.select("td a")

    print(f"  title cells: {len(title_cells)}")

    out, seen = [], set()
    for cell in title_cells:
        a = cell.find("a", href=True)
        if not a: continue
        name = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if not name or len(name.split()) < 2: continue
        if name in seen: continue
        if any(w in name.lower() for w in ("search","menu","login","sign in")): continue

        seen.add(name)
        # Split honorific off the name -> title
        m = TITLE_PREFIX_RE.match(name)
        if m:
            title = m.group(1).rstrip(".")
            clean_name = name[m.end():].strip()
        else:
            title = ""
            clean_name = name
        profile_url = urljoin(SOURCE, a["href"])
        out.append({"name": clean_name or name, "title": title,
                    "profile_url": profile_url, "program": PROGRAM})

    print(f"  {SCHOOL} {PROGRAM}: {len(out)} faculty")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school=?", (SCHOOL,))
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            (SCHOOL, r["program"], r["name"], r.get("title",""), r.get("profile_url",""), SOURCE)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    try:
        records = scrape()
    except Exception as e:
        print(f"  ERROR: {e}")
        records = []
    save(records)
    write_db(records)
    print("done.")
