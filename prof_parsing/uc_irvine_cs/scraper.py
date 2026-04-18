#!/usr/bin/env python3
"""UC Irvine — Donald Bren School of ICS / CS faculty."""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "UC Irvine"
PROGRAM = "CS (Donald Bren ICS)"
SOURCE  = "https://cs.ics.uci.edu/faculty/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for c in soup.select(".item--person"):
        n = c.select_one(".person__person-title")
        t = c.select_one(".person__job-title")
        a = c.find("a", href=True)
        if not n:
            continue
        name = n.get_text(" ", strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title = t.get_text(" ", strip=True) if t else ""
        href  = urljoin(SOURCE, a["href"]) if a else ""
        out.append({"name": name, "title": title,
                    "profile_url": href, "program": PROGRAM})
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
