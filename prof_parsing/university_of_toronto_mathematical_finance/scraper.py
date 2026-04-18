#!/usr/bin/env python3
"""Toronto MMF — the MMF program is jointly run with the Dept of Statistical
Sciences. The MMF site itself has no faculty listing (2026), so we harvest
the Statistics faculty directory which covers the program's core instructors."""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Toronto"
PROGRAM = "MMF (Statistical Sciences)"
SOURCE  = ("https://www.statistics.utoronto.ca/people/directories/all-faculty"
           "?sort_by=ppl_last_name_value&items_per_page=All")
BASE    = "https://www.statistics.utoronto.ca"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for row in soup.select(".views-row"):
        a = row.find("a", href=True)
        if not a:
            continue
        name = a.get_text(" ", strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        # title appears after the name in the row text — take the piece
        # between the name and the email/fields block.
        text = row.get_text("|", strip=True)
        parts = [p.strip() for p in text.split("|") if p.strip()]
        title = ""
        if name in parts:
            i = parts.index(name)
            if i + 1 < len(parts):
                title = parts[i + 1]
        seen.add(name)
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(BASE, a["href"]), "program": PROGRAM})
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
    records = scrape()
    save(records)
    write_db(records)
    print("done.")
