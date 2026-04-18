#!/usr/bin/env python3
"""Boston University Questrom — MS in Mathematical Finance. Faculty = Finance
department (dept id 1171 in Questrom's JSON). The Finance page embeds the full
faculty JSON in a data-profiles attribute, which we parse directly."""
import json, sqlite3, re, html
from pathlib import Path
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Boston University"
PROGRAM = "MFE (MSMF, Questrom Finance)"
SOURCE  = "https://www.bu.edu/questrom/faculty/academic-departments/finance/"
FINANCE_DEPT_ID = 1171

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=30)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    section = soup.select_one("section.wp-block-amp-directory[data-profiles]")
    if not section:
        print("  no data-profiles section on page")
        return []
    raw = section["data-profiles"]
    profiles = json.loads(raw)  # BS4 already decodes HTML entities in attributes
    out, seen = [], set()
    for p in profiles:
        depts = p.get("faculty-departments") or []
        if FINANCE_DEPT_ID not in depts:
            continue
        name = p.get("name", "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        position = p.get("position") or []
        title = position[0] if position else ""
        out.append({"name": name, "title": title,
                    "profile_url": p.get("url",""),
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
