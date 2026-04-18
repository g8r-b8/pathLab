#!/usr/bin/env python3
"""UCLA Anderson — MFE faculty. Anderson does not publish a dedicated MFE
faculty list; the program is taught by the Finance area, so we filter the
Anderson directory by profile URL area = /finance/."""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "UCLA"
PROGRAM = "MFE (Anderson Finance)"
SOURCE  = "https://www.anderson.ucla.edu/faculty-and-research/faculty-directory"
BASE    = "https://www.anderson.ucla.edu"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for c in soup.select(".card--person"):
        a = c.find("a", href=True)
        if not a:
            continue
        href = a["href"]
        if "/finance/" not in href:
            continue
        name_el = c.select_one(".profile-name")
        title_el = c.select_one(".bio-card__field-text")
        name = name_el.get_text(" ", strip=True) if name_el else ""
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title = title_el.get_text(" ", strip=True) if title_el else ""
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(BASE, href),
                    "program": PROGRAM})
    print(f"  {SCHOOL} {PROGRAM}: {len(out)} faculty")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school=? AND program=?", (SCHOOL, PROGRAM))
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            (SCHOOL, r["program"], r["name"], r.get("title",""), r.get("profile_url",""), SOURCE)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    records = scrape()
    save(records)
    write_db(records)
    print("done.")
